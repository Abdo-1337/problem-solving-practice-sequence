"""Flexible, DAG-based Skill Tree model & honest evidence progression."""

from __future__ import annotations

from collections import defaultdict
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..models import Problem, Sequence, difficulty_bucket
from ..practice_log import PracticeEvent
from .models import SkillEdge, SkillNode, SkillProgress


CANONICAL_SKILLS: Tuple[SkillNode, ...] = (
    # Data Structures
    SkillNode("arrays", "Arrays", "Data Structures", "Contiguous indexing, in-place scans, and subarray invariants."),
    SkillNode("strings", "Strings", "Data Structures", "Character manipulation, parsing, and pattern matching.", prerequisites=("arrays",)),
    SkillNode("linked_lists", "Linked Lists", "Data Structures", "Pointer rewiring, dummy heads, and list invariants."),
    SkillNode("stacks", "Stacks", "Data Structures", "LIFO state tracking, delimiter matching, and expression evaluation."),
    SkillNode("queues", "Queues", "Data Structures", "FIFO buffering, level-order simulation, and deques."),
    SkillNode("hash_tables", "Hash Tables", "Data Structures", "O(1) lookups, frequency counting, and complement indexing.", aliases=("hashing", "hash map", "hashmap", "hash sets")),
    SkillNode("trees", "Trees", "Data Structures", "Hierarchical traversal, recursion on subtrees, and depth properties.", aliases=("tree traversal",)),
    SkillNode("bst", "Binary Search Trees", "Data Structures", "Ordered tree invariants, bounds propagation, and predecessor/successor.", prerequisites=("trees", "binary_search"), aliases=("binary search tree",)),
    SkillNode("heaps", "Heaps & Priority Queues", "Data Structures", "Top-K maintenance, greedy scheduling, and streaming extrema.", aliases=("heap", "priority queue", "priority queues")),
    SkillNode("graphs", "Graphs", "Data Structures", "Adjacency representations, components, and path connectivity.", aliases=("graph", "graph exploration")),

    # Algorithms
    SkillNode("binary_search", "Binary Search", "Algorithms", "Monotonic predicate partitioning and boundary convergence.", prerequisites=("arrays",)),
    SkillNode("sorting", "Sorting & Intervals", "Algorithms", "Custom comparators, interval merging, and order-based pruning.", prerequisites=("arrays",), aliases=("sorting", "intervals")),
    SkillNode("recursion", "Recursion", "Algorithms", "Base cases, recurrence decomposition, and call-stack reasoning."),
    SkillNode("backtracking", "Backtracking", "Algorithms", "Constraint search over decision trees with state rollback.", prerequisites=("recursion",)),
    SkillNode("dynamic_programming", "Dynamic Programming", "Algorithms", "Overlapping subproblems, state transitions, and memoization/tabulation.", prerequisites=("recursion",), aliases=("dp", "memoization")),
    SkillNode("greedy", "Greedy Algorithms", "Algorithms", "Exchange arguments and locally optimal choice properties.", prerequisites=("sorting",), aliases=("greedy",)),

    # Problem-Solving Patterns
    SkillNode("two_pointers", "Two Pointers", "Problem-Solving Patterns", "Converging or staggered indices eliminating nested loops.", prerequisites=("arrays",)),
    SkillNode("sliding_window", "Sliding Window", "Problem-Solving Patterns", "Dynamic contiguous window expansion and contraction.", prerequisites=("arrays",)),
    SkillNode("prefix_sum", "Prefix Sum", "Problem-Solving Patterns", "Cumulative state differences for O(1) range queries.", prerequisites=("arrays", "hash_tables")),
    SkillNode("fast_slow_pointers", "Fast & Slow Pointers", "Problem-Solving Patterns", "Cycle detection and midpoint discovery with constant space.", prerequisites=("linked_lists",), aliases=("fast and slow pointers", "floyd cycle")),
    SkillNode("bfs", "Breadth-First Search", "Problem-Solving Patterns", "Shortest unweighted paths and level-by-level exploration.", prerequisites=("trees", "graphs", "queues"), aliases=("breadth-first search", "breadth first search")),
    SkillNode("dfs", "Depth-First Search", "Problem-Solving Patterns", "Component discovery, cycle checks, and path enumeration.", prerequisites=("trees", "graphs", "recursion"), aliases=("depth-first search", "depth first search")),
    SkillNode("topological_sort", "Topological Sort", "Problem-Solving Patterns", "DAG dependency ordering via Kahn's algorithm or post-order DFS.", prerequisites=("graphs", "bfs"), aliases=("topological sorting", "kahn")),
    SkillNode("union_find", "Union Find", "Problem-Solving Patterns", "Disjoint-set connectivity with path compression and union by rank.", prerequisites=("graphs",), aliases=("disjoint set", "dsu")),
    SkillNode("monotonic_stack", "Monotonic Stack", "Problem-Solving Patterns", "Next greater/smaller element sweeps in linear amortized time.", prerequisites=("stacks", "arrays"), aliases=("monotone stack",)),

    # Advanced Techniques
    SkillNode("bit_manipulation", "Bit Manipulation", "Advanced Techniques", "Bitmasks, parity invariants, and bitwise state packing.", aliases=("bits", "bitmask")),
    SkillNode("divide_and_conquer", "Divide & Conquer", "Advanced Techniques", "Balanced split-solve-combine recurrences.", prerequisites=("recursion", "sorting"), aliases=("divide and conquer",)),
    SkillNode("advanced_graphs", "Advanced Graph Algorithms", "Advanced Techniques", "Dijkstra, Bellman-Ford, MST, and weighted shortest paths.", prerequisites=("graphs", "heaps"), aliases=("shortest path", "dijkstra", "mst")),
    SkillNode("advanced_dp", "Advanced Dynamic Programming", "Advanced Techniques", "Bitmask DP, interval DP, and state compression optimizations.", prerequisites=("dynamic_programming",), aliases=("advanced dp", "tree dp", "bitmask dp")),
)

_CANONICAL_BY_ID: Dict[str, SkillNode] = {n.skill_id: n for n in CANONICAL_SKILLS}

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _norm_key(raw: str) -> str:
    return " ".join(_SLUG_RE.sub(" ", (raw or "").lower()).split())


def _build_alias_lookup() -> Dict[str, str]:
    lookup: Dict[str, str] = {}
    for node in CANONICAL_SKILLS:
        lookup[_norm_key(node.skill_id)] = node.skill_id
        lookup[_norm_key(node.name)] = node.skill_id
        # Singular fallback cleanly for plural canonical names
        norm_name = _norm_key(node.name)
        if norm_name.endswith("s") and len(norm_name) > 4:
            lookup.setdefault(norm_name[:-1], node.skill_id)
        for alias in node.aliases:
            lookup[_norm_key(alias)] = node.skill_id
    return lookup


_ALIAS_TO_ID: Dict[str, str] = _build_alias_lookup()


def resolve_topic_to_skill(
    raw_topic: str,
    topic_aliases: Optional[Dict[str, str]] = None,
) -> Tuple[str, str, bool]:
    """Map an arbitrary topic string to ``(skill_id, display_name, is_custom)``.

    Never creates duplicate keys across capitalization/punctuation variants.
    """
    cleaned = " ".join((raw_topic or "").split()).strip()
    if not cleaned:
        return ("custom:general", "General Practice", True)

    nk = _norm_key(cleaned)

    # 1. Explicit user alias map first
    if topic_aliases:
        for raw_k, target in topic_aliases.items():
            if _norm_key(raw_k) == nk:
                if target in _CANONICAL_BY_ID:
                    node = _CANONICAL_BY_ID[target]
                    return (node.skill_id, node.name, False)
                t_nk = _norm_key(target)
                if t_nk in _ALIAS_TO_ID:
                    node = _CANONICAL_BY_ID[_ALIAS_TO_ID[t_nk]]
                    return (node.skill_id, node.name, False)

    # 2. Canonical exact / alias match
    if nk in _ALIAS_TO_ID:
        node = _CANONICAL_BY_ID[_ALIAS_TO_ID[nk]]
        return (node.skill_id, node.name, False)

    # 3. Substring match on unambiguous multi-word / compound canonical topic names
    #    (e.g., "Data Structures & Arrays" -> matches "Arrays" if only one clear match)
    matched_ids = [
        node.skill_id
        for node in CANONICAL_SKILLS
        if len(_norm_key(node.name)) >= 5 and _norm_key(node.name) in nk.split()
    ]
    if len(matched_ids) == 1:
        node = _CANONICAL_BY_ID[matched_ids[0]]
        return (node.skill_id, node.name, False)

    # 4. Deterministic custom skill node
    slug = "_".join(nk.split()) or "general"
    return (f"custom:{slug}", cleaned, True)


def detect_skill_cycles(nodes: Iterable[SkillNode]) -> List[Tuple[str, ...]]:
    """Detect any prerequisite cycles safely via iterative/guarded DFS."""
    prereq_map = {n.skill_id: tuple(n.prerequisites) for n in nodes}
    visiting: Set[str] = set()
    visited: Set[str] = set()
    cycles: List[Tuple[str, ...]] = []

    def _dfs(curr: str, stack: List[str]) -> None:
        if curr in visited:
            return
        visiting.add(curr)
        stack.append(curr)
        for nxt in prereq_map.get(curr, ()):
            if nxt in visiting:
                start = stack.index(nxt) if nxt in stack else 0
                cycles.append(tuple(stack[start:] + [nxt]))
            elif nxt not in visited and nxt in prereq_map:
                _dfs(nxt, stack)
        stack.pop()
        visiting.remove(curr)
        visited.add(curr)

    for sid in prereq_map:
        if sid not in visited:
            _dfs(sid, [])
    return cycles


EVIDENCE_STATE_LABELS: Dict[str, str] = {
    "not_explored": "Not explored",
    "exploring": "Exploring",
    "practising": "Practising",
    "developing": "Developing",
    "strong_evidence": "Strong evidence",
}


def _classify_skill_evidence(
    *,
    completed: int,
    independent: int,
    evaluated: int,
    sessions: int,
    criteria_hits: int,
    difficulties_completed: Set[str],
) -> Tuple[str, str, int, str]:
    """Conservatively classify skill progress without exaggerating mastery."""
    if completed == 0 and sessions == 0:
        return (
            "not_explored",
            EVIDENCE_STATE_LABELS["not_explored"],
            0,
            "No recorded practice or completions yet in this concept.",
        )

    ind_rate = (independent / evaluated * 100.0) if evaluated > 0 else 0.0
    has_mid_or_hard = "Medium" in difficulties_completed or "Hard" in difficulties_completed

    # Percentage measures evidence accumulation toward Strong Evidence criteria
    # (up to 5 completions = 40%, up to 3 independent = 30%, Medium/Hard = 15%, depth criteria = 15%).
    pct = min(40, completed * 8)
    pct += min(30, independent * 10)
    if has_mid_or_hard:
        pct += 15
    pct += min(15, criteria_hits * 5)
    if completed == 0 and sessions > 0:
        pct = max(5, min(15, sessions * 5))
    pct = min(100, pct)

    if (
        completed >= 5
        and evaluated >= 4
        and ind_rate >= 70.0
        and has_mid_or_hard
        and criteria_hits >= 2
    ):
        state = "strong_evidence"
        summary = (
            f"Strong evidence: {completed} solved ({independent}/{evaluated} solo, "
            f"{criteria_hits} depth criteria hits, includes Medium/Hard)."
        )
    elif completed >= 3 and (independent >= 2 or has_mid_or_hard):
        state = "developing"
        summary = (
            f"Developing: {completed} solved across {len(difficulties_completed) or 1} tier(s) "
            f"({independent} independent)."
        )
    elif completed >= 2 or sessions >= 3:
        state = "practising"
        summary = (
            f"Practising: {completed} problem(s) completed across {sessions} practice session(s)."
        )
    else:
        state = "exploring"
        summary = (
            f"Exploring: {completed} problem(s) completed, {sessions} session(s) — keep building breadth."
        )

    return (state, EVIDENCE_STATE_LABELS[state], pct, summary)


def compute_skill_tree(
    sequences: List[Sequence],
    events: List[PracticeEvent],
    *,
    custom_topics: Tuple[str, ...] = (),
    topic_aliases: Optional[Dict[str, str]] = None,
) -> Tuple[Tuple[SkillProgress, ...], Tuple[SkillEdge, ...], Tuple[str, ...]]:
    """Build full Skill Tree progress, edges, and safe study recommendations."""
    nodes_by_id: Dict[str, SkillNode] = dict(_CANONICAL_BY_ID)
    custom_seen_norm: Set[str] = set()

    def _ensure_node(raw_topic: str) -> str:
        sid, disp, is_custom = resolve_topic_to_skill(raw_topic, topic_aliases=topic_aliases)
        if is_custom and sid not in nodes_by_id:
            nk = _norm_key(disp)
            if nk not in custom_seen_norm:
                custom_seen_norm.add(nk)
                nodes_by_id[sid] = SkillNode(
                    skill_id=sid,
                    name=disp,
                    category="Custom Topics",
                    description=f"User-defined focus area discovered from sequences/history ({disp}).",
                    is_custom=True,
                )
        return sid

    for ct in custom_topics:
        _ensure_node(ct)

    # Aggregate evidence per skill ID
    comp_probs_by_skill: Dict[str, Set[str]] = defaultdict(set)
    comp_diffs_by_skill: Dict[str, Set[str]] = defaultdict(set)
    seq_ids_by_skill: Dict[str, List[str]] = defaultdict(list)
    next_prob_by_skill: Dict[str, Tuple[str, str]] = {}
    prob_topic_lookup: Dict[Tuple[str, str], str] = {}
    prob_diff_lookup: Dict[Tuple[str, str], str] = {}

    for seq in sequences:
        comp_set = set(seq.completed_problem_ids)
        avail = None
        for p in seq.problems:
            if p.id not in comp_set:
                if p.id == seq.current_problem_id:
                    avail = p
                    break
                elif avail is None:
                    avail = p

        for p in seq.problems:
            raw_t = (p.topic or seq.topic).strip()
            sid = _ensure_node(raw_t)
            prob_topic_lookup[(seq.id, p.id)] = sid
            prob_diff_lookup[(seq.id, p.id)] = difficulty_bucket(p.difficulty)
            if seq.id not in seq_ids_by_skill[sid]:
                seq_ids_by_skill[sid].append(seq.id)
            if p.id in comp_set:
                comp_probs_by_skill[sid].add(p.id)
                comp_diffs_by_skill[sid].add(difficulty_bucket(p.difficulty))
            elif sid not in next_prob_by_skill:
                chosen = avail if (avail and ((avail.topic or seq.topic).strip() == raw_t)) else p
                next_prob_by_skill[sid] = (chosen.title, seq.title)

    # Overlay event evidence (also preserves completed/session counts for deleted sequences!)
    sessions_by_skill: Dict[str, int] = defaultdict(int)
    ind_by_skill: Dict[str, int] = defaultdict(int)
    hints_by_skill: Dict[str, int] = defaultdict(int)
    struggle_by_skill: Dict[str, int] = defaultdict(int)
    eval_by_skill: Dict[str, int] = defaultdict(int)
    crit_hits_by_skill: Dict[str, int] = defaultdict(int)

    for ev in events:
        if ev.action not in ("repeat", "move_on", "mark_for_later"):
            continue
        raw_t = (ev.topic or ev.sequence_topic or "").strip()
        sid = prob_topic_lookup.get((ev.sequence_id, ev.problem_id)) or _ensure_node(raw_t)
        sessions_by_skill[sid] += 1
        if ev.action == "move_on" and ev.problem_id:
            comp_probs_by_skill[sid].add(ev.problem_id)
            db = prob_diff_lookup.get((ev.sequence_id, ev.problem_id)) or difficulty_bucket(ev.difficulty)
            if db:
                comp_diffs_by_skill[sid].add(db)
        if ev.self_evaluation:
            eval_by_skill[sid] += 1
            if ev.self_evaluation == "solved_independently":
                ind_by_skill[sid] += 1
            elif ev.self_evaluation == "solved_with_hints":
                hints_by_skill[sid] += 1
            elif ev.self_evaluation == "struggled":
                struggle_by_skill[sid] += 1
        if ev.evaluation_criteria:
            crit_hits_by_skill[sid] += len(ev.evaluation_criteria)

    # Build forward edges (prerequisite -> child) safely
    children_map: Dict[str, List[str]] = defaultdict(list)
    edges: List[SkillEdge] = []
    for node in nodes_by_id.values():
        for pre in node.prerequisites:
            if pre in nodes_by_id and pre != node.skill_id:
                edges.append(SkillEdge(source_id=pre, target_id=node.skill_id))
                children_map[pre].append(node.skill_id)

    progress_list: List[SkillProgress] = []
    progress_by_id: Dict[str, SkillProgress] = {}
    for node in nodes_by_id.values():
        sid = node.skill_id
        completed_cnt = len(comp_probs_by_skill.get(sid, set()))
        state_key, lbl, pct, summary = _classify_skill_evidence(
            completed=completed_cnt,
            independent=ind_by_skill.get(sid, 0),
            evaluated=eval_by_skill.get(sid, 0),
            sessions=sessions_by_skill.get(sid, 0),
            criteria_hits=crit_hits_by_skill.get(sid, 0),
            difficulties_completed=comp_diffs_by_skill.get(sid, set()),
        )
        nxt_prob, nxt_seq = next_prob_by_skill.get(sid, (None, None))
        sp = SkillProgress(
            node=node,
            evidence_state=state_key,
            evidence_label=lbl,
            evidence_pct=pct,
            evidence_summary=summary,
            completed_count=completed_cnt,
            independent_count=ind_by_skill.get(sid, 0),
            hints_count=hints_by_skill.get(sid, 0),
            struggle_count=struggle_by_skill.get(sid, 0),
            sessions_count=sessions_by_skill.get(sid, 0),
            criteria_hits=crit_hits_by_skill.get(sid, 0),
            difficulties_completed=tuple(sorted(comp_diffs_by_skill.get(sid, set()))),
            sequence_ids=tuple(seq_ids_by_skill.get(sid, [])),
            next_available_problem=nxt_prob,
            next_available_sequence_title=nxt_seq,
            unlocks_next=tuple(children_map.get(sid, [])),
        )
        progress_list.append(sp)
        progress_by_id[sid] = sp

    # Soft guidance recommendations derived from DAG relationships & available problems
    recs: List[str] = []
    for sp in progress_list:
        if sp.evidence_state in ("practising", "developing", "strong_evidence"):
            for child_id in sp.unlocks_next:
                child = progress_by_id.get(child_id)
                if child and child.evidence_state == "not_explored" and child.next_available_problem:
                    recs.append(
                        f"Your work in {sp.node.name} connects naturally to {child.node.name} — "
                        f"try '{child.next_available_problem}' in '{child.next_available_sequence_title}'."
                    )
                    break
        if len(recs) >= 3:
            break

    if not recs:
        for sp in progress_list:
            if sp.next_available_problem and sp.evidence_state in ("not_explored", "exploring"):
                recs.append(
                    f"Explore {sp.node.name}: start with '{sp.next_available_problem}' "
                    f"in '{sp.next_available_sequence_title}'."
                )
            if len(recs) >= 2:
                break

    return (tuple(progress_list), tuple(edges), tuple(recs))
