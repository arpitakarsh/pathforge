# PROJECT.md - PATHFORGE Architecture and System Specifications

## System Overview

PATHFORGE is an adaptive, state-driven learning engine that transforms
unstructured study resources into a target-driven, personalized mastery path.
Every concept, question, explanation, and schedule choice is anchored to the
learner's uploaded materials.

## Pipeline Diagram

STAGE 00: SHARED FOUNDATION
[01 Knowledge Store] [02 Deterministic Logic] [03 LLM Task Layer] [04 Workflow Controller]

STAGE 01 Ingestion -> STAGE 02 Knowledge Construction -> STAGE 03 Adaptive Assessment
                                                                  |
                                                                  v
FEEDBACK LOOPS <- STAGE 05 Learning Adaptation <- STAGE 04 Study Planner

## Stage Pipeline Summary

stage_00_shared_foundation
  Role: persistence models, vector stores, graph math engines, LLM client
  abstractions, base workflow controllers.
  Stack: TypeScript / Python / NetworkX (PostgreSQL or SQLite for storage).

stage_01_ingestion
  Role: goal definition, learner baseline, multi-format document parsing,
  semantic chunking, indexing with page-level provenance.
  Stack: Python / TypeScript.

stage_02_knowledge_construction
  Role: concept extraction, prerequisite mapping, cycle detection and repair,
  PYQ analysis, question bank generation.
  Stack: Python / NetworkX / LangChain.

stage_03_adaptive_assessment
  Role: coverage-aware diagnostic selection, rubric evaluation, mastery updates,
  knowledge profile.
  Stack: TypeScript / Python.

stage_04_study_planner
  Role: goal scoping, mastery filtering, priority scheduling, feasibility
  check, day-by-day plan, user approval.
  Stack: Pure Python / TypeScript.

stage_05_learning_adaptation
  Role: daily session loading, grounded tutoring, practice grading, state
  updates, spaced revision, replanning.
  Stack: LangGraph / TypeScript / Python.

## Feedback and Loop Control Flows

1. Next question loop (Stage 03): after each mastery update, choose the next
   diagnostic item until the confidence threshold or question limit is hit.
2. Adjust loop (Stage 04): if the schedule is infeasible, return to priority
   scheduling and apply coverage/depth trade-offs.
3. Edit loop (Stage 02 and Stage 04): user edits to concepts, prerequisites, or
   the plan rerun the relevant downstream steps.
4. Replan / next day loop (Stage 05 -> Stage 04): end-of-day mastery updates,
   revision interval adjustment, and schedule regeneration when needed.
   All loops must have a max-iteration guard.

## Invariant Core System Rules

- No Orphan Concepts: every concept must link to a valid source anchor and sit
  inside a validated Directed Acyclic Graph (DAG).
- Deterministic Isolation: cycle removal, topological sorting, mastery
  probability math, and schedule packing run without any LLM.
- Strict Grounding: tutoring and feedback in Stage 05 must cite source chunks
  stored in Stage 01 (source id + page number + chunk id).