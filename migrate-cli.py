#!/usr/bin/env python3
"""
Standalone Database Migration CLI for FuzeAgent

This script can be run outside of Docker for local development and CI/CD.

Usage:
    python migrate-cli.py --help
    python migrate-cli.py status
    python migrate-cli.py up
    python migrate-cli.py down 20250129_120002  
    python migrate-cli.py create add_user_preferences
    python migrate-cli.py reset

Environment Variables:
    DATABASE_URL - PostgreSQL connection string
    MIGRATIONS_DIR - Path to migrations directory (optional)
"""

import sys
import os
import asyncio
from pathlib import Path

# Add the orchestrator directory to the path for imports
sys.path.insert(0, str(Path(__file__).parent / "services" / "orchestrator"))

try:
    from migrate import main as migrate_main
except ImportError as e:
    print(f"❌ Failed to import migration modules: {e}")
    print("Make sure you're running from the project root directory")
    sys.exit(1)

if __name__ == "__main__":
    if not os.environ.get("DATABASE_URL"):
        print("❌ DATABASE_URL is required; configure the FuzeInfra PostgreSQL connection")
        sys.exit(2)

    print("🔧 FuzeAgent Migration CLI")
    print("📍 Database: configured through DATABASE_URL (value hidden)")
    print(f"📁 Migrations: {os.environ.get('MIGRATIONS_DIR', 'Using default')}")
    print("-" * 50)
    
    # Run the migration CLI
    asyncio.run(migrate_main())
