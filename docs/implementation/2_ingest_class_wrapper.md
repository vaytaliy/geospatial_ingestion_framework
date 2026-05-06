Your goal is to create class wrapper which would allow easy run of ingestion code
Currently in ingestion_tool.py all code is run from __main__. But we will need to import and run this functionality from another file

Check comments prefixed with "#TODO ITER2" and read the instructions.
In the end we will instantiate and run ingestion using PgFileIngest class

You will create sample usage of PgFileIngest in the __main__ replacing the messy code that exists there currently