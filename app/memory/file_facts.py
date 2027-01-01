"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.file_facts import *
from assistant_core.memory.file_facts import (
    FILE_FACTS_SYSTEM as FILE_FACTS_SYSTEM,
    drain_file_facts as drain_file_facts,
    extract_file_facts_task as extract_file_facts_task,
    facts_notice as facts_notice,
    pack_windows as pack_windows,
    request_file_facts as request_file_facts,
    run_file_facts as run_file_facts,
    select_even_chunks as select_even_chunks,
    _BACKGROUND as _BACKGROUND,
    _enqueue as _enqueue,
    _file_complete as _file_complete,
    _reserve_window as _reserve_window,
    _window_user as _window_user,
)
