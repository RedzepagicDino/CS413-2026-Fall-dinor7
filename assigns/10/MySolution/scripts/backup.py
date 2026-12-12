"""Create, validate, or restore a SQLite backup without copying a live file."""
import sqlite3,sys
def main():
 action=sys.argv[1]; source=sys.argv[2]
 target=sys.argv[3] if len(sys.argv)>3 else None
 if action=='backup':
  with sqlite3.connect(source) as live, sqlite3.connect(target) as backup: live.backup(backup)
 elif action=='check':
  with sqlite3.connect(source) as db: print(db.execute('PRAGMA integrity_check').fetchone()[0])
 elif action=='restore' and target:
  with sqlite3.connect(source) as backup,sqlite3.connect(target) as live: backup.backup(live)
 else: raise SystemExit('backup|check|restore SOURCE TARGET')
if __name__=='__main__': main()
