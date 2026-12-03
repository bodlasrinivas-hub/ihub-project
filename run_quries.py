import sqlite3
import pandas as pd

# Connect to our database
conn = sqlite3.connect("data/tataplay.db")

# Read the SQL query from our file
with open("sql/queries.sql", "r") as file:
    query = file.read()

# Execute the query and display results
result = pd.read_sql_query(query, conn)

print(result)

# Close database connection
conn.close()