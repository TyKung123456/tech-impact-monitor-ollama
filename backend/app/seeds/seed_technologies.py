
import csv, sys
from app.db import SessionLocal
from app.models import Technology

def main(path: str):
    db = SessionLocal()
    added = 0
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        # Accept flexible headers
        for row in reader:
            name = row.get('name') or row.get('technology') or row.get('Technology') or row.get('tech') or ''
            if not name: 
                continue
            aliases = row.get('aliases','') or row.get('alias','') or ''
            eol = row.get('eol_date','') or row.get('eol','') or ''
            owner = row.get('owner_vendor','') or row.get('owner','') or row.get('vendor','') or ''
            exists = db.query(Technology).filter(Technology.name==name).first()
            if exists:
                if not exists.aliases and aliases: exists.aliases = aliases
                if not exists.eol_date and eol: exists.eol_date = eol
                if not exists.owner_vendor and owner: exists.owner_vendor = owner
                db.add(exists)
            else:
                db.add(Technology(name=name, aliases=aliases, eol_date=eol, owner_vendor=owner))
                added += 1
        db.commit()
    print(f"Imported/updated technologies. Added: {added}")

if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else 'backend/seeds/SW-Architecture.csv'
    main(path)
