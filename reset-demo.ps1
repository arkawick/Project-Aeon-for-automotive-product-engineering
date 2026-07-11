# reset-demo.ps1
# Pre-demo reset: removes the agent's own design-analysis records (aeon_*) from
# both memory stores so new predictions ground on real warranty history and the
# wf_seed_004 hero match surfaces on top again. Safe to run any time; it never
# touches seed or ingested failure records. Run it right before you present.
#
# Usage (from anywhere):  powershell -ExecutionPolicy Bypass -File .\reset-demo.ps1

$ErrorActionPreference = "Stop"
# Pipe to native stdin as ASCII (no BOM) so cypher-shell doesn't choke on a byte-order mark.
$OutputEncoding = [System.Text.Encoding]::ASCII

# Work from the aeon/ folder (where docker-compose.yml lives), relative to this script.
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $scriptDir "aeon")

Write-Host "Clearing agent self-analyses (aeon_*) from ChromaDB..." -ForegroundColor Cyan
$py = @'
from core.instances import chroma as c
ids = [i for i in c.collection.get(include=[])["ids"] if i.startswith("aeon_")]
if ids:
    c.collection.delete(ids=ids)
print("chroma cleared:", len(ids), "| remaining:", len(c.collection.get(include=[])["ids"]))
'@
$py | docker compose exec -T backend python -

Write-Host "Clearing aeon_* from Neo4j (and orphaned modes/actions)..." -ForegroundColor Cyan
# Passed as one argument (no double quotes inside, so PowerShell won't mangle it)
# to avoid the BOM that stdin piping prepends.
$cy = "MATCH (r:FailureRecord) WHERE r.id STARTS WITH 'aeon_' DETACH DELETE r; MATCH (m:FailureMode) WHERE NOT (m)<-[:HAS_MODE]-() DETACH DELETE m; MATCH (a:CorrectiveAction) WHERE NOT (a)<-[:RESOLVED_BY]-() AND NOT (a)<-[:MITIGATED_BY]-() DETACH DELETE a;"
docker compose exec -T neo4j cypher-shell -u neo4j -p aeon_neo4j $cy

Write-Host "Verifying hero match (impeller-speed query)..." -ForegroundColor Cyan
$verify = @'
import asyncio
from services.rerank import recall
async def m():
    hits = await recall("Increase impeller speed by 15%", context={"component":"coolant_pump","subsystem":"thermal"}, top_k=3, require_fix_evidence=True)
    for h in hits:
        print("  ", h["id"], "blended=%.3f" % h["similarity"], h.get("match_reasons"))
asyncio.run(m())
'@
$verify | docker compose exec -T backend python -

Write-Host ""
Write-Host "Demo memory reset. Top result should be wf_seed_004 (>= 0.50 = cited as the strong match)." -ForegroundColor Green
