#!/bin/zsh
# ./run.sh import | start | stop   (Neo4j Community 2026.09 unpacked in ~/tools; checksum checked against dist.neo4j.org)
set -e
cd "$(dirname "$0")"
export NEO4J_HOME=$HOME/tools/neo4j-community-2026.09.0
export NEO4J_CONF=$PWD/neo4j/conf
export JAVA_OPTS="--add-opens=java.base/java.nio=ALL-UNNAMED"   # the bulk importer needs direct buffers on Java 21
case "$1" in
  import)
    HEAP_SIZE=1g $NEO4J_HOME/bin/neo4j-admin database import full neo4j --overwrite-destination \
      --nodes=Flight=data/import/flights.csv --nodes=Airport=data/import/airports.csv \
      --relationships=data/import/next.csv --relationships=data/import/from.csv --relationships=data/import/to.csv;;
  start)
    $NEO4J_HOME/bin/neo4j start >/dev/null
    until nc -z 127.0.0.1 7688 2>/dev/null; do sleep 1; done; echo "neo4j bolt://127.0.0.1:7688";;
  stop)
    $NEO4J_HOME/bin/neo4j stop >/dev/null || true; echo stopped;;
esac
