.PHONY: help test-connection init-sample-data

help:
	@echo "FuzeAgent database utilities use DATABASE_URL from FuzeInfra."
	@echo "test-connection    Check the configured database connection"
	@echo "init-sample-data   Insert sample records into the configured database"

test-connection:
	@test -n "$$DATABASE_URL" || (echo "Set DATABASE_URL from the FuzeInfra handoff" >&2; exit 2)
	cd ../database_service && python test_connection.py

init-sample-data:
	@test -n "$$DATABASE_URL" || (echo "Set DATABASE_URL from the FuzeInfra handoff" >&2; exit 2)
	cd ../database_service && python init_sample_data.py
