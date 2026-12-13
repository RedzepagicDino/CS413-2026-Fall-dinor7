"""Demonstrate SQLite atomicity using a deliberately rolled-back transaction."""
import sqlite3,sys
path=sys.argv[1]
db=sqlite3.connect(path); db.execute('PRAGMA foreign_keys=ON')
before=db.execute('SELECT count(*) FROM programs').fetchone()[0]
try:
 db.execute('BEGIN IMMEDIATE'); db.execute("INSERT INTO programs(id,owner_id,name,description,source,created_at,updated_at,revision) SELECT 'fault-demo',id,'fault-demo','','0','now','now',1 FROM accounts LIMIT 1"); raise RuntimeError('simulated interruption before commit')
except RuntimeError: db.rollback()
after=db.execute('SELECT count(*) FROM programs').fetchone()[0]
print('prior state preserved' if before==after else 'unexpected partial write')
print(db.execute('PRAGMA integrity_check').fetchone()[0])
db.close()
