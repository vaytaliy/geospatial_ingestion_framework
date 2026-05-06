import asyncio
import asyncpg
import csv
import json
from datetime import datetime
from typing import Callable
from enum import Enum
from config_manager import Config, Secrets
from datetime import timedelta
from dataclasses import dataclass

class PartitionType(Enum):
    DATERANGE = 1
    LIST = 2

class PartitionColumn:
    """Encapsulates partitioning metadata for a single column level."""
    def __init__(self, name: str, ptype: PartitionType, granularity: str = 'quarter'):
        self.name = name
        self.ptype = ptype
        self.granularity = granularity

async def ensure_partition_exists(
    conn: asyncpg.Connection, 
    part_values: tuple, 
    part_columns: list[PartitionColumn], 
    target_table: str
):
    current_parent = target_table
    current_suffix = target_table

    for i, (val, pc) in enumerate(zip(part_values, part_columns)):
        # 1. Determine Suffix and Bounds based on Class Attributes
        if pc.ptype == PartitionType.DATERANGE:
            if pc.granularity == 'year':
                start_dt = datetime(val.year, 1, 1)
                end_dt = datetime(val.year + 1, 1, 1)
                node_name = f"{val.year}"
            elif pc.granularity == 'month':
                start_dt = datetime(val.year, val.month, 1)
                end_month, end_year = (val.month + 1, val.year) if val.month < 12 else (1, val.year + 1)
                end_dt = datetime(end_year, end_month, 1)
                node_name = f"{val.year}_m{val.month:02d}"
            elif pc.granularity == 'day':
                start_dt = datetime(val.year, val.month, val.day)
                end_dt = start_dt + timedelta(days=1)
                node_name = f"{val.year}_m{val.month:02d}_d{val.day:02d}"
            else: # quarter
                quarter = (val.month - 1) // 3 + 1
                q_start_m = (quarter - 1) * 3 + 1
                start_dt = datetime(val.year, q_start_m, 1)
                em, ey = (q_start_m + 3, val.year) if q_start_m <= 9 else (1, val.year + 1)
                end_dt = datetime(ey, em, 1)
                node_name = f"{val.year}_q{quarter}"
            
            bound_sql = f"FOR VALUES FROM ('{start_dt.isoformat()}') TO ('{end_dt.isoformat()}')"
        else:
            node_name = str(val).lower()
            bound_sql = f"FOR VALUES IN ('{val}')"

        # 2. Build the Partition Table
        partition_table_name = f"{current_suffix}_{node_name}"
        
        # Setup sub-partitioning if another level exists
        sub_partition_sql = ""
        if i < len(part_columns) - 1:
            next_pc = part_columns[i+1]
            sub_partition_sql = f"PARTITION BY {next_pc.ptype.value.upper()} ({next_pc.name})"

        await conn.execute(f"""
            CREATE TABLE IF NOT EXISTS {partition_table_name} 
            PARTITION OF {current_parent} 
            {bound_sql} 
            {sub_partition_sql};
        """)

        current_parent = partition_table_name
        current_suffix = partition_table_name

async def ingest_partitioned(
    db_config: dict,
    target_table: str,
    data: list[dict], 
    part_columns: list[PartitionColumn], 
    apply_formatting_fn: Callable[[dict], None], 
    columns_fn: Callable[[dict], tuple],
    output_columns: list[str]
):
    conn = await asyncpg.connect(**db_config)
    try:
        formatted_rows = []
        required_partitions = set()
        
        # Extract column names from the class instances
        part_keys = [pc.name for pc in part_columns]

        for item in data:
            if apply_formatting_fn: 
                apply_formatting_fn(item)

            # Store the unique values for partition checks
            required_partitions.add(tuple(item[k] for k in part_keys))
            formatted_rows.append(columns_fn(item))

        # Ensure schema structure
        for part_vals in required_partitions:
            await ensure_partition_exists(conn, part_vals, part_columns, target_table)

        # High-speed binary copy
        await conn.copy_records_to_table(
            target_table, records=formatted_rows, columns=output_columns
        )
        print(f"Ingested {len(formatted_rows)} records into {target_table}.")
    finally:
        await conn.close()


def load_csv_data(csv_path: str) -> list[dict]:
    """Load CSV data into a list of dictionaries."""
    data = []
    with open(csv_path, mode='r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            data.append(row)
    return data


def batch_generator(data: list[dict], batch_size: int):
    """Yield successive batch_size chunks from data."""
    for i in range(0, len(data), batch_size):
        yield data[i:i + batch_size]


@dataclass
class IngestionConfig:
    """Configuration for a single CSV ingestion job."""
    csv_path: str
    target_table: str
    column_mapping: list[str]
    output_columns: list[str]
    batch_size: int = 1000
    partition: list[dict] = None

    @classmethod
    def from_json(cls, json_path: str) -> 'IngestionConfig':
        """Load IngestionConfig from a JSON file containing a single config object."""
        with open(json_path, 'r') as f:
            config = json.load(f)
        return cls(
            csv_path=config['csv_path'],
            target_table=config['target_table'],
            column_mapping=config['column_mapping'],
            output_columns=config['output_columns'],
            batch_size=config.get('batch_size', 1000),
            partition=config.get('partition', None)
        )


class PgFileIngest:
    """High-level wrapper for partitioned PostgreSQL CSV ingestion."""

    def __init__(self, db_config: dict, config: IngestionConfig):
        self.db_config = db_config
        self.config = config
        self._part_columns = self._build_partition_columns()

    @classmethod
    def from_json(cls, db_config: dict, json_path: str) -> 'PgFileIngest':
        """Instantiate PgFileIngest from a JSON config file."""
        config = IngestionConfig.from_json(json_path)
        return cls(db_config, config)

    def _build_partition_columns(self) -> list[PartitionColumn]:
        """Build PartitionColumn list from config."""
        part_columns = []
        if self.config.partition:
            for part in self.config.partition:
                ptype = PartitionType.DATERANGE if part['type'] == 'daterange' else PartitionType.LIST
                granularity = part.get('granularity', 'quarter')
                part_columns.append(PartitionColumn(name=part['column'], ptype=ptype, granularity=granularity))
        return part_columns

    @staticmethod
    def _apply_formatting(item: dict):
        """Convert empty strings to None and parse known date columns."""
        for key, value in item.items():
            if value == '':
                item[key] = None
            elif key == 'modification_date' and value is not None:
                try:
                    item[key] = datetime.strptime(value, '%d/%m/%Y').date()
                except ValueError:
                    pass

    def _columns_fn(self, item: dict) -> tuple:
        """Extract values from item according to column_mapping."""
        return tuple(item[col] for col in self.config.column_mapping)

    async def run(self):
        """Execute the ingestion: load CSV, format, and ingest in batches."""
        data = load_csv_data(self.config.csv_path)

        for batch in batch_generator(data, self.config.batch_size):
            await ingest_partitioned(
                db_config=self.db_config,
                target_table=self.config.target_table,
                data=batch,
                part_columns=self._part_columns,
                apply_formatting_fn=self._apply_formatting,
                columns_fn=self._columns_fn,
                output_columns=self.config.output_columns
            )


# --- Example Usage ---
if __name__ == "__main__":
    # Load secrets
    sec = Secrets().from_local_file('.env')
    db_config = {
        "user": sec.get_value('MAPDB_USER'),
        "password": sec.get_value('MAPDB_PASSWORD'),
        "database": sec.get_value("MAPDB_DATABASE"),
        "host": sec.get_value("MAPDB_HOST")
    }

    # Example 1: Load from JSON config file
    # ingest = PgFileIngest.from_json(db_config, 'ingestion.json')
    # asyncio.run(ingest.run())

    # Example 2: Manual IngestionConfig
    config = IngestionConfig(
        csv_path="docker/db/seed_data/country_info.csv",
        target_table="country_info",
        column_mapping=["iso", "country", "capital", "area", "population", "continent"],
        output_columns=["iso", "country", "capital", "area_sq_km", "population", "continent"],
        batch_size=100
    )
    ingest = PgFileIngest(db_config, config)
    asyncio.run(ingest.run())
