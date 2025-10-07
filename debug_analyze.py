#!/usr/bin/env python3
"""
Debug script for Analyze endpoint issue
สคริปต์ debug สำหรับปัญหา Analyze endpoint
"""

import asyncio
import sys
import os
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.main import app
from app.db import engine, SessionLocal
from app.models import Article, Technology, ArticleTech
from app.settings import settings
from sqlalchemy import text

def check_database_tables():
    """ตรวจสอบตารางในฐานข้อมูล"""
    print("🔍 Checking database tables...")
    
    try:
        with engine.connect() as conn:
            # ตรวจสอบตารางที่มีอยู่
            result = conn.execute(text("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """))
            tables = [row[0] for row in result.fetchall()]
            
            print(f"   📊 Found {len(tables)} tables:")
            for table in tables:
                print(f"     - {table}")
            
            # ตรวจสอบตาราง articles
            if 'articles' in tables:
                result = conn.execute(text("SELECT COUNT(*) FROM articles"))
                count = result.scalar()
                print(f"   📰 Articles table: {count} records")
                
                # แสดงตัวอย่างข้อมูล
                if count > 0:
                    result = conn.execute(text("SELECT id, title, topic FROM articles LIMIT 3"))
                    print("   📝 Sample articles:")
                    for row in result.fetchall():
                        print(f"     - ID {row[0]}: {row[1][:50]}... (Topic: {row[2]})")
            else:
                print("   ❌ Articles table not found!")
            
            # ตรวจสอบตาราง SW-Architecture
            if 'SW-Architecture' in tables:
                result = conn.execute(text('SELECT COUNT(*) FROM "SW-Architecture"'))
                count = result.scalar()
                print(f"   🏗️  SW-Architecture table: {count} records")
                
                # แสดงตัวอย่างข้อมูล
                if count > 0:
                    result = conn.execute(text('SELECT name, owner_vendor, category FROM "SW-Architecture" LIMIT 3'))
                    print("   🔧 Sample technologies:")
                    for row in result.fetchall():
                        print(f"     - {row[0]} (Owner: {row[1]}, Category: {row[2]})")
            else:
                print("   ❌ SW-Architecture table not found!")
                
            return True
            
    except Exception as e:
        print(f"   ❌ Database error: {e}")
        return False

def check_analyze_endpoint():
    """ตรวจสอบ endpoint /analyze"""
    print("\n🔍 Checking analyze endpoint...")
    
    try:
        # ตรวจสอบว่ามี articles ในฐานข้อมูลหรือไม่
        db = SessionLocal()
        try:
            articles = db.query(Article).limit(1).all()
            if not articles:
                print("   ❌ No articles found in database!")
                print("   💡 You need to add some articles first before analyzing")
                return False
            
            article = articles[0]
            print(f"   ✅ Found article ID {article.id}: {article.title[:50]}...")
            
            # ทดสอบการเรียก analyze endpoint
            from fastapi.testclient import TestClient
            client = TestClient(app)
            
            response = client.post("/analyze", json={"article_id": article.id})
            print(f"   📡 Analyze endpoint response: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ Analysis successful!")
                print(f"     - Topic: {data.get('topic')}")
                print(f"     - Impact Score: {data.get('impact_score')}")
                print(f"     - Matched Technologies: {len(data.get('matched_internal', []))}")
                return True
            else:
                print(f"   ❌ Analyze failed: {response.text}")
                return False
                
        finally:
            db.close()
            
    except Exception as e:
        print(f"   ❌ Analyze endpoint error: {e}")
        return False

def check_internal_systems():
    """ตรวจสอบการโหลดข้อมูล internal systems"""
    print("\n🔍 Checking internal systems loading...")
    
    try:
        from app.ai import load_internal_systems
        
        systems = load_internal_systems(None)
        print(f"   📊 Loaded {len(systems)} internal systems")
        
        if systems:
            print("   🔧 Sample internal systems:")
            for i, system in enumerate(systems[:3]):
                print(f"     {i+1}. {system.get('name')} (Owner: {system.get('owner', 'Unknown')})")
        else:
            print("   ⚠️  No internal systems loaded")
            print(f"   💡 Check INTERNAL_SYSTEM_TABLE setting: {settings.internal_system_table}")
        
        return len(systems) > 0
        
    except Exception as e:
        print(f"   ❌ Internal systems error: {e}")
        return False

def create_sample_article():
    """สร้างบทความตัวอย่างสำหรับทดสอบ"""
    print("\n🔍 Creating sample article...")
    
    try:
        db = SessionLocal()
        try:
            # ตรวจสอบว่ามีบทความอยู่แล้วหรือไม่
            existing = db.query(Article).first()
            if existing:
                print(f"   ✅ Article already exists: ID {existing.id}")
                return existing.id
            
            # สร้างบทความใหม่
            article = Article(
                url="https://example.com/sample-article",
                canonical_url="https://example.com/sample-article",
                source="example.com",
                title="Sample Article About Technology",
                text="This is a sample article about technology that mentions Apache HTTP Server and MySQL database.",
                published_at="2024-01-01 00:00:00",
                topic="Technology",
                reason="Sample article for testing",
                impact_score=50.0,
                hash="sample_hash_123"
            )
            
            db.add(article)
            db.commit()
            db.refresh(article)
            
            print(f"   ✅ Created sample article: ID {article.id}")
            return article.id
            
        finally:
            db.close()
            
    except Exception as e:
        print(f"   ❌ Error creating sample article: {e}")
        return None

async def main():
    """ฟังก์ชันหลักสำหรับการ debug"""
    print("🚀 Tech Impact Monitor - Analyze Endpoint Debug")
    print("=" * 60)
    
    # ตรวจสอบการตั้งค่า
    print(f"📋 Configuration:")
    print(f"   Database URL: {settings.database_url[:30]}...")
    print(f"   Internal System Table: {settings.internal_system_table}")
    print(f"   Ollama Base URL: {settings.ollama_base_url}")
    print()
    
    # ตรวจสอบตารางในฐานข้อมูล
    db_ok = check_database_tables()
    
    # ตรวจสอบการโหลด internal systems
    internal_ok = check_internal_systems()
    
    # สร้างบทความตัวอย่างถ้าจำเป็น
    article_id = create_sample_article()
    
    # ตรวจสอบ analyze endpoint
    analyze_ok = check_analyze_endpoint()
    
    # สรุปผลลัพธ์
    print("\n📊 Debug Summary:")
    print("=" * 60)
    print(f"Database Tables: {'✅ OK' if db_ok else '❌ FAIL'}")
    print(f"Internal Systems: {'✅ OK' if internal_ok else '❌ FAIL'}")
    print(f"Analyze Endpoint: {'✅ OK' if analyze_ok else '❌ FAIL'}")
    
    if not analyze_ok:
        print("\n💡 Troubleshooting Tips:")
        print("1. Make sure you have articles in the 'articles' table")
        print("2. Check that SW-Architecture table exists and has data")
        print("3. Verify Ollama is running on the correct port")
        print("4. Check API server logs for detailed error messages")
    
    return 0 if (db_ok and internal_ok and analyze_ok) else 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
