#!/usr/bin/env python3
"""
Test script for Tech Impact Monitor configuration
ทดสอบการตั้งค่าระบบตามข้อกำหนด
"""

import asyncio
import os
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from app.ai import load_internal_systems, _call_ollama, _call_google
from app.settings import settings

async def test_ollama_connection():
    """ทดสอบการเชื่อมต่อ Ollama"""
    print("🔍 Testing Ollama connection...")
    print(f"   Ollama URL: {settings.ollama_base_url}")
    print(f"   Model: {settings.llm_model_name}")
    
    if not settings.ollama_base_url:
        print("   ❌ Ollama base URL not configured")
        return False
    
    try:
        test_prompt = "Hello, please respond with a simple greeting."
        response, metadata = await _call_ollama(settings.llm_model_name, test_prompt, timeout=10.0)
        
        if response:
            print(f"   ✅ Ollama connection successful")
            print(f"   Response: {response[:100]}...")
            return True
        else:
            print("   ❌ Ollama returned empty response")
            return False
    except Exception as e:
        print(f"   ❌ Ollama connection failed: {e}")
        return False

async def test_google_ai_connection():
    """ทดสอบการเชื่อมต่อ Google AI"""
    print("🔍 Testing Google AI connection...")
    print(f"   Model: {settings.google_model_name}")
    
    if not settings.google_api_key:
        print("   ⚠️  Google API key not configured (optional)")
        return False
    
    try:
        test_prompt = "Hello, please respond with a simple greeting."
        response, metadata = await _call_google(settings.google_model_name, test_prompt, temperature=0.1)
        
        if response:
            print(f"   ✅ Google AI connection successful")
            print(f"   Response: {response[:100]}...")
            return True
        else:
            print("   ❌ Google AI returned empty response")
            return False
    except Exception as e:
        print(f"   ❌ Google AI connection failed: {e}")
        return False

def test_sw_architecture_table():
    """ทดสอบการโหลดข้อมูลจากตาราง SW-Architecture"""
    print("🔍 Testing SW-Architecture table...")
    print(f"   Table name: {settings.internal_system_table}")
    
    try:
        # Load internal systems from table
        systems = load_internal_systems(None)
        
        if systems:
            print(f"   ✅ Successfully loaded {len(systems)} systems from SW-Architecture table")
            
            # Show first few systems as examples
            for i, system in enumerate(systems[:3]):
                print(f"   System {i+1}: {system.get('name', 'Unknown')}")
                if system.get('owner'):
                    print(f"     Owner: {system.get('owner')}")
                if system.get('description'):
                    print(f"     Description: {system.get('description')[:50]}...")
            
            return True
        else:
            print("   ❌ No systems loaded from SW-Architecture table")
            return False
    except Exception as e:
        print(f"   ❌ Failed to load from SW-Architecture table: {e}")
        return False

def test_configuration():
    """ทดสอบการตั้งค่าทั้งหมด"""
    print("🔍 Testing configuration...")
    
    print(f"   Database URL: {settings.database_url[:20]}..." if settings.database_url else "   Database URL: Not configured")
    print(f"   Redis URL: {settings.redis_url}")
    print(f"   Meili URL: {settings.meili_url}")
    print(f"   Internal System Table: {settings.internal_system_table}")
    print(f"   Ollama Base URL: {settings.ollama_base_url}")
    print(f"   Google API Key: {'Configured' if settings.google_api_key else 'Not configured'}")
    
    return True

async def main():
    """ฟังก์ชันหลักสำหรับการทดสอบ"""
    print("🚀 Tech Impact Monitor Configuration Test")
    print("=" * 50)
    
    # Test configuration
    test_configuration()
    print()
    
    # Test SW-Architecture table
    sw_arch_success = test_sw_architecture_table()
    print()
    
    # Test Ollama connection
    ollama_success = await test_ollama_connection()
    print()
    
    # Test Google AI connection
    google_success = await test_google_ai_connection()
    print()
    
    # Summary
    print("📊 Test Summary:")
    print("=" * 50)
    print(f"SW-Architecture Table: {'✅ PASS' if sw_arch_success else '❌ FAIL'}")
    print(f"Ollama Connection: {'✅ PASS' if ollama_success else '❌ FAIL'}")
    print(f"Google AI Connection: {'✅ PASS' if google_success else '⚠️  SKIP (optional)'}")
    
    if sw_arch_success and (ollama_success or google_success):
        print("\n🎉 System is ready to use!")
        return 0
    else:
        print("\n⚠️  System needs configuration adjustments")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
