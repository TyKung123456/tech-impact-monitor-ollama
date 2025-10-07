#!/usr/bin/env python3
"""
Create sample data for testing
สร้างข้อมูลตัวอย่างสำหรับการทดสอบ
"""

import sys
from pathlib import Path
from datetime import datetime

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.db import SessionLocal, engine
from app.models import Article, Technology, ArticleTech
from sqlalchemy import text

def create_sample_articles():
    """สร้างบทความตัวอย่าง"""
    print("📰 Creating sample articles...")
    
    db = SessionLocal()
    try:
        # ตรวจสอบว่ามีบทความอยู่แล้วหรือไม่
        existing_count = db.query(Article).count()
        if existing_count > 0:
            print(f"   ✅ Already have {existing_count} articles")
            return True
        
        # ข้อมูลบทความตัวอย่าง
        sample_articles = [
            {
                "url": "https://techcrunch.com/apache-eol-announcement",
                "title": "Apache HTTP Server End of Life Announcement",
                "text": "Apache Software Foundation announces end of life for Apache HTTP Server 2.4. Organizations using this web server should plan migration to newer alternatives.",
                "source": "TechCrunch",
                "topic": "EOL/EOS",
                "reason": "Important EOL announcement affecting web infrastructure",
                "impact_score": 85.0,
                "technologies": ["Apache HTTP Server", "Apache"]
            },
            {
                "url": "https://security.com/mysql-vulnerability-cve",
                "title": "Critical MySQL Vulnerability CVE-2024-1234 Discovered",
                "text": "Security researchers discovered a critical vulnerability in MySQL database server that could allow remote code execution. Immediate patching recommended.",
                "source": "Security Weekly",
                "topic": "Security",
                "reason": "Critical security vulnerability requiring immediate attention",
                "impact_score": 95.0,
                "technologies": ["MySQL", "MySQL Database"]
            },
            {
                "url": "https://technews.com/react-license-change",
                "title": "React.js License Change Affects Enterprise Users",
                "text": "Meta announces changes to React.js licensing that may affect enterprise users. Companies should review their React usage and consider alternatives.",
                "source": "Tech News",
                "topic": "Policy",
                "reason": "License change affecting enterprise React users",
                "impact_score": 70.0,
                "technologies": ["React", "React.js", "ReactJS"]
            },
            {
                "url": "https://devops.com/docker-acquisition",
                "title": "Docker Inc. Acquisition by Major Cloud Provider",
                "text": "Docker Inc. has been acquired by a major cloud provider, raising questions about the future of Docker's open-source projects and enterprise offerings.",
                "source": "DevOps Weekly",
                "topic": "Ownership",
                "reason": "Major acquisition affecting Docker ecosystem",
                "impact_score": 80.0,
                "technologies": ["Docker", "Docker Engine", "Docker Platform"]
            },
            {
                "url": "https://database.com/postgresql-performance-update",
                "title": "PostgreSQL 16 Performance Improvements",
                "text": "PostgreSQL 16 introduces significant performance improvements for large-scale database operations, including better query optimization and parallel processing.",
                "source": "Database Weekly",
                "topic": "Technology",
                "reason": "Performance improvements for PostgreSQL users",
                "impact_score": 60.0,
                "technologies": ["PostgreSQL", "Postgres"]
            },
            {
                "url": "https://kubernetes.io/security-advisory",
                "title": "Kubernetes Security Advisory - Container Escape Vulnerability",
                "text": "Kubernetes project releases security advisory for container escape vulnerability affecting multiple versions. Cluster administrators should upgrade immediately.",
                "source": "Kubernetes Blog",
                "topic": "Security",
                "reason": "Critical security vulnerability in Kubernetes",
                "impact_score": 90.0,
                "technologies": ["Kubernetes", "K8s"]
            }
        ]
        
        created_count = 0
        for article_data in sample_articles:
            # สร้างบทความ
            article = Article(
                url=article_data["url"],
                canonical_url=article_data["url"],
                source=article_data["source"],
                title=article_data["title"],
                text=article_data["text"],
                published_at=datetime.utcnow(),
                topic=article_data["topic"],
                reason=article_data["reason"],
                impact_score=article_data["impact_score"],
                hash=f"sample_{created_count}_hash"
            )
            
            db.add(article)
            db.commit()
            db.refresh(article)
            
            # สร้างเทคโนโลยีและเชื่อมโยง
            for tech_name in article_data["technologies"]:
                # หาหรือสร้างเทคโนโลยี
                tech = db.query(Technology).filter(Technology.name == tech_name).first()
                if not tech:
                    tech = Technology(
                        name=tech_name,
                        aliases="",
                        eol_date="",
                        owner_vendor=""
                    )
                    db.add(tech)
                    db.commit()
                    db.refresh(tech)
                
                # เชื่อมโยงบทความกับเทคโนโลยี
                article_tech = ArticleTech(
                    article_id=article.id,
                    tech_id=tech.id
                )
                db.add(article_tech)
            
            db.commit()
            created_count += 1
            print(f"   ✅ Created article: {article.title[:50]}...")
        
        print(f"   🎉 Successfully created {created_count} sample articles")
        return True
        
    except Exception as e:
        print(f"   ❌ Error creating sample articles: {e}")
        db.rollback()
        return False
    finally:
        db.close()

def create_sw_architecture_table():
    """สร้างตาราง SW-Architecture และข้อมูลตัวอย่าง"""
    print("🏗️  Creating SW-Architecture table...")
    
    try:
        with engine.connect() as conn:
            # ตรวจสอบว่าตารางมีอยู่แล้วหรือไม่
            result = conn.execute(text("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name = 'SW-Architecture'
                )
            """))
            
            if result.scalar():
                print("   ✅ SW-Architecture table already exists")
                
                # ตรวจสอบข้อมูล
                result = conn.execute(text('SELECT COUNT(*) FROM "SW-Architecture"'))
                count = result.scalar()
                print(f"   📊 Table has {count} records")
                return True
            
            # สร้างตาราง SW-Architecture
            conn.execute(text("""
                CREATE TABLE "SW-Architecture" (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    aliases TEXT,
                    owner_vendor VARCHAR(255),
                    description TEXT,
                    category VARCHAR(100),
                    tags TEXT,
                    technology_type VARCHAR(100),
                    tier VARCHAR(50),
                    department VARCHAR(100),
                    maintainer VARCHAR(255),
                    company VARCHAR(255),
                    organization VARCHAR(255),
                    software_name VARCHAR(255),
                    product_name VARCHAR(255),
                    tool_name VARCHAR(255),
                    alternative_names TEXT,
                    other_names TEXT,
                    summary TEXT,
                    notes TEXT,
                    details TEXT,
                    overview TEXT,
                    purpose TEXT,
                    classification VARCHAR(100),
                    type VARCHAR(100),
                    domain VARCHAR(100),
                    area VARCHAR(100),
                    keywords TEXT,
                    labels TEXT,
                    technologies TEXT,
                    frameworks TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            # เพิ่มข้อมูลตัวอย่าง
            sample_technologies = [
                {
                    "name": "Apache HTTP Server",
                    "aliases": "Apache, httpd, Apache2",
                    "owner_vendor": "Apache Software Foundation",
                    "description": "Open-source web server software that powers a large percentage of the world's websites",
                    "category": "Web Server",
                    "tags": "web,server,apache,http,open-source",
                    "technology_type": "Web Server",
                    "tier": "Production",
                    "department": "Infrastructure"
                },
                {
                    "name": "MySQL",
                    "aliases": "MySQL Database, MySQL Server",
                    "owner_vendor": "Oracle Corporation",
                    "description": "Relational database management system based on SQL",
                    "category": "Database",
                    "tags": "database,mysql,rdbms,sql,relational",
                    "technology_type": "Database",
                    "tier": "Production",
                    "department": "Data Management"
                },
                {
                    "name": "React",
                    "aliases": "React.js, ReactJS, React Library",
                    "owner_vendor": "Meta (Facebook)",
                    "description": "JavaScript library for building user interfaces, especially web applications",
                    "category": "Frontend Framework",
                    "tags": "javascript,react,frontend,ui,library,spa",
                    "technology_type": "Frontend Framework",
                    "tier": "Production",
                    "department": "Frontend Development"
                },
                {
                    "name": "Docker",
                    "aliases": "Docker Engine, Docker Platform",
                    "owner_vendor": "Docker Inc.",
                    "description": "Containerization platform for developing, shipping, and running applications",
                    "category": "Containerization",
                    "tags": "docker,container,virtualization,devops,deployment",
                    "technology_type": "Container Platform",
                    "tier": "Production",
                    "department": "DevOps"
                },
                {
                    "name": "PostgreSQL",
                    "aliases": "Postgres, PostgreSQL Database",
                    "owner_vendor": "PostgreSQL Global Development Group",
                    "description": "Advanced open-source relational database system",
                    "category": "Database",
                    "tags": "database,postgresql,postgres,rdbms,sql,open-source",
                    "technology_type": "Database",
                    "tier": "Production",
                    "department": "Data Management"
                },
                {
                    "name": "Kubernetes",
                    "aliases": "K8s, Kubernetes Engine",
                    "owner_vendor": "Cloud Native Computing Foundation",
                    "description": "Container orchestration system for automating deployment, scaling, and management",
                    "category": "Container Orchestration",
                    "tags": "kubernetes,k8s,container,orchestration,devops,scaling",
                    "technology_type": "Container Orchestration",
                    "tier": "Production",
                    "department": "DevOps"
                }
            ]
            
            for tech in sample_technologies:
                conn.execute(text("""
                    INSERT INTO "SW-Architecture" (
                        name, aliases, owner_vendor, description, category, tags,
                        technology_type, tier, department
                    ) VALUES (
                        :name, :aliases, :owner_vendor, :description, :category, :tags,
                        :technology_type, :tier, :department
                    )
                """), tech)
            
            conn.commit()
            print(f"   ✅ Created SW-Architecture table with {len(sample_technologies)} technologies")
            return True
            
    except Exception as e:
        print(f"   ❌ Error creating SW-Architecture table: {e}")
        return False

def main():
    """ฟังก์ชันหลัก"""
    print("🚀 Creating Sample Data for Tech Impact Monitor")
    print("=" * 50)
    
    # สร้างตาราง SW-Architecture
    sw_arch_ok = create_sw_architecture_table()
    
    # สร้างบทความตัวอย่าง
    articles_ok = create_sample_articles()
    
    # สรุปผลลัพธ์
    print("\n📊 Summary:")
    print("=" * 50)
    print(f"SW-Architecture Table: {'✅ OK' if sw_arch_ok else '❌ FAIL'}")
    print(f"Sample Articles: {'✅ OK' if articles_ok else '❌ FAIL'}")
    
    if sw_arch_ok and articles_ok:
        print("\n🎉 Sample data created successfully!")
        print("You can now test the analyze endpoint.")
    else:
        print("\n⚠️  Some issues occurred. Check the error messages above.")
    
    return 0 if (sw_arch_ok and articles_ok) else 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
