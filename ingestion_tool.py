import asyncio
import asyncpg
from datetime import datetime
from typing import Callable
from enum import Enum
from config_manager import Config, Secrets
from datetime import timedelta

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
    batch_data: list[dict], 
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

        for item in batch_data:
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

# --- Example Usage ---
if __name__ == "__main__":
    sample_data = [
        {
            "id": "img_001",
            "captured_at": "01/06/2025", # June 1st
            "is_pano": True,
            "width": 8192,
            "height": 4096,
            "camera_type": "spherical",
            "compass_angle": 182.5,
            "storage_path": "/mnt/data/img_001.jpg",
            "geoname_id": 2950159, # Berlin
            "lon": 13.4050,
            "lat": 52.5200
        }
    ]
    
    def format(item: dict):
        item['captured_at'] = datetime.strptime(item['captured_at'], '%d/%m/%Y')
    
    cm = Config().from_local_file('config.json')
    sec = Secrets().from_local_file('.env')

    db_config = cm.get_part("map_db")
    # at = mapillary_config.get_part("auth", "access_token").get_value()
    
    db_config = {
        "user": sec.get_value('MAPDB_USER'),
        "password":  sec.get_value('MAPDB_PASSWORD'),
        "database": sec.get_value("MAPDB_DATABASE"),
        "host":  sec.get_value("MAPDB_HOST")
    }

    (asyncio.run(
        ingest_partitioned(
            db_config = db_config,
            target_table = 'street_images',
            data=sample_data,
            part_columns=[
                PartitionColumn(name='captured_at', ptype=PartitionType.DATERANGE, granularity='month')
            ], #what columns used in partitioning. types: 'daterange', 'list'
            apply_formatting_fn=(lambda item:
                datetime.strptime(item['captured_at'], '%d/%m/%Y') #perform some cleanup or logic to columns
            ),            
            columns=(lambda item:  #select columns
                (
                    item['id'],            
                    item['captured_at'],   
                    item['is_pano'],       
                    item['width'],         
                    item['height'],        
                    item['camera_type'],   
                    item['compass_angle'], 
                    item['storage_path'],  
                    item['geoname_id'],    
                    # Convert Lon/Lat to PostGIS WKT format
                    f"SRID=4326;POINT({item['lon']} {item['lat']})"              
                    )
                ),
            output_columns=['id', 'captured_at', 'is_pano', 'width', 'height', 
                'camera_type', 'compass_angle', 'storage_path', 'geoname_id', 'geom'
                ] #this is final selection of cols, must be mapped 
            )
        )
    )