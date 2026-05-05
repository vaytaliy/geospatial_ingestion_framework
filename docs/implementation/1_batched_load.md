We need to do batch processing and load of csv data (see folder: ./docker/db/seed_data). The starter code for such data ingestion can be found in ingestion_tool.py. 

1. Check __main__ part for example usage - this ingests some arbitrary .csv data to some specified table. ingest_partitioned should be done in loop with set batch sizes, so that not all sample_data goes as input at once. These batch sizes are specified as parameter too

2. Prepare ingestion.json schema so that calling ingest_partitioned function could be parametrized. ingestion_json contains list of ingestion configs, so that user doesn't need to modify code on what data they want to be loaded into postgres. Each config also allows specifying batch size for ingestion as per requirement nr. 1

3. In the __main__ change the sample load object to use all_countries.csv which will go into all_countries postgres table. Keep in mind the .env file contains db connection info. You will only make code changes I will myself later run scripts to validate changes