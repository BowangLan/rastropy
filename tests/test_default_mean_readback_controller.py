"""The genuine outer controller maps all non-clean outcomes to exit2."""

import pytest

from benchmarks.default_mean_support.readback import TREE_CONTROLLER_SHA, controller_outcome


def records(worker, outer, *, resource=None, parent=None, empty=True, unchanged=True):
    return (
        {"worker_exit_code": worker, "outer_exit_code": outer},
        {
            "returncode": worker,
            "resource_violation": resource,
            "parent_exception": parent,
            "owned_tree_empty": empty,
            "owned_group_empty": empty,
        },
        {"unchanged": unchanged},
    )


@pytest.mark.parametrize("worker,outer", [(0, 0), (1, 2), (2, 2), (-9, 2)])
def test_preserves_worker_exit_and_checks_actual_controller_mapping(worker, outer):
    terminal, process, continuity = records(worker, outer)
    value = controller_outcome(terminal, process, continuity, TREE_CONTROLLER_SHA)
    assert value["worker_exit_code"] == worker and value["outer_exit_code"] == outer
    assert value["controller_success"] is (worker == 0)


@pytest.mark.parametrize("worker", [0, -15])
def test_resource_failure_never_becomes_controller_success_even_if_worker_was_zero(worker):
    terminal, process, continuity = records(worker, 2, resource="owned process RSS cap")
    value = controller_outcome(terminal, process, continuity, TREE_CONTROLLER_SHA)
    assert value["controller_success"] is False
    assert value["resource_violation"] == "owned process RSS cap"


def test_controller_monitor_error_cannot_qualify_a_zero_worker():
    terminal, process, continuity = records(0, 2, parent="observer failure")
    assert controller_outcome(terminal, process, continuity, TREE_CONTROLLER_SHA)[
        "controller_success"
    ] is False


@pytest.mark.parametrize("worker,outer", [(1, 1), (2, 0), (0, 2)])
def test_rejects_fabricated_outer_code_for_an_otherwise_clean_record(worker, outer):
    with pytest.raises(AssertionError):
        controller_outcome(*records(worker, outer), TREE_CONTROLLER_SHA)


@pytest.mark.parametrize("broken", ["closure", "continuity", "worker_receipt", "source"])
def test_failed_closure_or_unbound_source_is_not_audited_as_closed(broken):
    terminal, process, continuity = records(1, 2)
    source = TREE_CONTROLLER_SHA
    if broken == "closure":
        process["owned_tree_empty"] = False
    elif broken == "continuity":
        continuity["unchanged"] = False
    elif broken == "worker_receipt":
        terminal["worker_exit_code"] = 2
    else:
        source = "0" * 64
    with pytest.raises(AssertionError):
        controller_outcome(terminal, process, continuity, source)
