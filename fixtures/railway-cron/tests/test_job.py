from fixture_railway_cron.job import VERSION, run


def test_a_run_reports_the_version_it_ran() -> None:
    assert run() == {"status": "done", "version": VERSION}
