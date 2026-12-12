"""Create, validate, or restore a SQLite backup without copying a live file."""
import sqlite3,sys
def main():
 action,source,target=sys.argv[1:4]
 if action=='backup':
  with sqlite3.connect(source) as live, sqlite3.connect(target) as backup: live.backup(backup)
 elif action=='check':
  with sqlite3.connect(source) as db: print(db.execute('PRAGMA integrity_check').fetchone()[0])
 elif action=='restore':
  with sqlite3.connect(source) as backup,sqlite3.connect(target) as live: backup.backup(live)
 else: raise SystemExit('backup|check|restore SOURCE TARGET')
if __name__=='__main__': main()
