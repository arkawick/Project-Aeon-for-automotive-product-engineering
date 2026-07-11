import os
import time
import asyncio
from typing import Any


class Neo4jStore:
    """Graph memory: components, failure modes, corrective actions.

    Schema:
      (FailureRecord)-[:OCCURRED_IN]->(Component)-[:PART_OF]->(Subsystem)
      (FailureRecord)-[:HAS_MODE]->(FailureMode)
      (FailureRecord)-[:RESOLVED_BY]->(CorrectiveAction)
      (FailureMode)-[:MITIGATED_BY]->(CorrectiveAction)

    No-ops gracefully when Neo4j is unreachable (mock-fallback rule).
    """

    def __init__(self):
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "aeon_neo4j")
        self.driver = None
        self._last_connect_attempt = 0.0
        self._reconnect_cooldown = 5.0  # seconds between reconnect attempts
        self._connect()

    def _connect(self):
        self._last_connect_attempt = time.monotonic()
        try:
            from neo4j import GraphDatabase

            self.driver = GraphDatabase.driver(
                self.uri, auth=(self.user, self.password)
            )
            self.driver.verify_connectivity()
            print(f"[Neo4jStore] Connected at {self.uri}")
        except Exception as exc:
            print(f"[Neo4jStore] Connection failed: {exc}. Running in no-op mode.")
            self.driver = None

    def _ensure_driver(self) -> bool:
        """Self-heal the cold-start race: if the driver never came up (Neo4j's
        bolt port lagged the backend at boot), retry the connection here instead
        of no-op'ing for the rest of the process life. Throttled so a genuinely
        down Neo4j doesn't get hammered on every call. Returns True if usable."""
        if self.driver is not None:
            return True
        if time.monotonic() - self._last_connect_attempt < self._reconnect_cooldown:
            return False
        self._connect()
        return self.driver is not None

    # ------------------------------------------------------------------
    # Sync helpers (run inside asyncio.to_thread)
    # ------------------------------------------------------------------

    def _run_query(self, cypher: str, **params) -> list[dict[str, Any]]:
        with self.driver.session() as session:
            result = session.run(cypher, **params)
            return [dict(r) for r in result]

    def _sync_store_failure(
        self,
        record_id: str,
        component_id: str,
        subsystem: str,
        failure_mode: str,
        corrective_action: str,
        severity: str = "medium",
    ) -> bool:
        with self.driver.session() as session:
            session.run(
                """
                MERGE (r:FailureRecord {id: $record_id})
                  SET r.severity = $severity, r.updated = timestamp()
                MERGE (c:Component {id: $component_id})
                MERGE (s:Subsystem {name: $subsystem})
                MERGE (c)-[:PART_OF]->(s)
                MERGE (r)-[:OCCURRED_IN]->(c)
                MERGE (m:FailureMode {name: $failure_mode})
                MERGE (r)-[:HAS_MODE]->(m)
                MERGE (a:CorrectiveAction {description: $corrective_action})
                  ON CREATE SET a.created = timestamp()
                MERGE (r)-[:RESOLVED_BY]->(a)
                MERGE (m)-[:MITIGATED_BY]->(a)
                  ON MATCH SET a.use_count = coalesce(a.use_count, 0) + 1
                """,
                record_id=record_id,
                component_id=component_id,
                subsystem=subsystem,
                failure_mode=failure_mode,
                corrective_action=corrective_action,
                severity=severity,
            )
        return True

    def _sync_find_failure_modes(self, component_id: str) -> dict[str, Any]:
        records = self._run_query(
            """
            MATCH (r:FailureRecord)-[:OCCURRED_IN]->(c:Component {id: $component_id})
            MATCH (r)-[:HAS_MODE]->(m:FailureMode)
            OPTIONAL MATCH (m)-[:MITIGATED_BY]->(a:CorrectiveAction)
            RETURN m.name AS failure_mode,
                   count(DISTINCT r) AS occurrence_count,
                   collect(DISTINCT a.description) AS corrective_actions
            ORDER BY occurrence_count DESC
            """,
            component_id=component_id,
        )
        return {"component_id": component_id, "records": records}

    def _sync_get_mode_history(self, failure_mode: str) -> list[dict[str, Any]]:
        """Return all failure records + corrective actions for a failure mode."""
        return self._run_query(
            """
            MATCH (r:FailureRecord)-[:HAS_MODE]->(m:FailureMode {name: $failure_mode})
            OPTIONAL MATCH (r)-[:RESOLVED_BY]->(a:CorrectiveAction)
            OPTIONAL MATCH (r)-[:OCCURRED_IN]->(c:Component)
            RETURN r.id AS record_id,
                   r.severity AS severity,
                   c.id AS component_id,
                   a.description AS corrective_action,
                   a.use_count AS action_use_count
            ORDER BY r.id DESC
            LIMIT 10
            """,
            failure_mode=failure_mode,
        )

    def _sync_get_record_graph(self, record_id: str) -> dict[str, Any]:
        rows = self._run_query(
            """
            MATCH (r:FailureRecord {id: $record_id})-[rel]->(n)
            RETURN labels(r)[0] AS from_label, r.id AS from_id,
                   type(rel) AS relationship,
                   labels(n)[0] AS to_label,
                   coalesce(n.id, n.name, n.description) AS to_id
            """,
            record_id=record_id,
        )
        nodes: list[dict] = [{"id": record_id, "label": "FailureRecord"}]
        edges: list[dict] = []
        seen: set[str] = {record_id}

        for row in rows:
            to_id = str(row["to_id"])
            if to_id not in seen:
                nodes.append({"id": to_id, "label": row["to_label"]})
                seen.add(to_id)
            edges.append({
                "from": record_id,
                "to": to_id,
                "type": row["relationship"],
            })
        return {"nodes": nodes, "edges": edges}

    def _sync_get_full_graph(self) -> dict[str, Any]:
        rows = self._run_query(
            """
            MATCH (n)-[r]->(m)
            RETURN labels(n)[0] AS from_label,
                   coalesce(n.id, n.name, n.description) AS from_id,
                   type(r) AS relationship,
                   labels(m)[0] AS to_label,
                   coalesce(m.id, m.name, m.description) AS to_id
            """
        )
        nodes: dict[str, dict] = {}
        edges: list[dict] = []
        for row in rows:
            from_id = str(row["from_id"])
            to_id = str(row["to_id"])
            if from_id not in nodes:
                nodes[from_id] = {"id": from_id, "label": row["from_label"]}
            if to_id not in nodes:
                nodes[to_id] = {"id": to_id, "label": row["to_label"]}
            edges.append({"source": from_id, "target": to_id, "type": row["relationship"]})
        return {"nodes": list(nodes.values()), "edges": edges}

    def _sync_get_top_failure_modes(self, limit: int = 10) -> list[dict[str, Any]]:
        return self._run_query(
            """
            MATCH (r:FailureRecord)-[:HAS_MODE]->(m:FailureMode)
            RETURN m.name AS failure_mode, count(r) AS occurrence_count
            ORDER BY occurrence_count DESC
            LIMIT $limit
            """,
            limit=limit,
        )

    # ------------------------------------------------------------------
    # Public async API
    # ------------------------------------------------------------------

    async def store_failure(
        self,
        record_id: str,
        component_id: str,
        subsystem: str,
        failure_mode: str,
        corrective_action: str,
        severity: str = "medium",
    ) -> bool:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return False
        try:
            return await asyncio.to_thread(
                self._sync_store_failure,
                record_id, component_id, subsystem, failure_mode, corrective_action, severity,
            )
        except Exception as exc:
            print(f"[Neo4jStore] store_failure error: {exc}")
            return False

    async def find_failure_modes(self, component_id: str) -> dict[str, Any]:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return {"component_id": component_id, "records": []}
        try:
            return await asyncio.to_thread(self._sync_find_failure_modes, component_id)
        except Exception as exc:
            print(f"[Neo4jStore] find_failure_modes error: {exc}")
            return {"component_id": component_id, "records": []}

    async def get_mode_history(self, failure_mode: str) -> list[dict[str, Any]]:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return []
        try:
            return await asyncio.to_thread(self._sync_get_mode_history, failure_mode)
        except Exception as exc:
            print(f"[Neo4jStore] get_mode_history error: {exc}")
            return []

    async def get_record_graph(self, record_id: str) -> dict[str, Any]:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return {"nodes": [], "edges": []}
        try:
            return await asyncio.to_thread(self._sync_get_record_graph, record_id)
        except Exception as exc:
            print(f"[Neo4jStore] get_record_graph error: {exc}")
            return {"nodes": [], "edges": []}

    async def get_full_graph(self) -> dict[str, Any]:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return {"nodes": [], "edges": []}
        try:
            return await asyncio.to_thread(self._sync_get_full_graph)
        except Exception as exc:
            print(f"[Neo4jStore] get_full_graph error: {exc}")
            return {"nodes": [], "edges": []}

    async def get_top_failure_modes(self, limit: int = 10) -> list[dict[str, Any]]:
        if self.driver is None and not await asyncio.to_thread(self._ensure_driver):
            return []
        try:
            return await asyncio.to_thread(self._sync_get_top_failure_modes, limit)
        except Exception as exc:
            print(f"[Neo4jStore] get_top_failure_modes error: {exc}")
            return []

    def __del__(self):
        if self.driver:
            try:
                self.driver.close()
            except Exception:
                pass
