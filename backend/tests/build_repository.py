from pathlib import Path

from services.service_container import ServiceContainer

services = ServiceContainer()

repo = Path.cwd()
services.repository_indexer.index_repository(repo)

print("Vector count:", services.vector_store.count())