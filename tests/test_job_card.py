from pathlib import Path

from linkedin import Linkedin
from linkedin_easy_apply.job_card import (
    APPLY_KIND_EASY,
    APPLY_KIND_MISSING,
    SKIP_ALREADY_APPLIED,
    SKIP_NO_EASY_APPLY,
    SKIP_NO_JOB_ID,
    SKIP_TITLE_FILTER,
    SKIP_UNKNOWN_CARD,
    SKIP_WORKPLACE,
    SearchCard,
    apply_card_fallbacks,
    card_skip_decision,
    jobs_allowed_to_open,
    normalize_job_id,
    parse_aria_label,
    parse_search_card,
    parse_search_cards,
    parse_semantic_card,
    should_skip_workplace,
)

FIXTURE = Path(__file__).parent / "fixtures" / "job_search_cards.html"


def test_normalize_job_id_accepts_urn_and_url():
    assert normalize_job_id("4461000001") == "4461000001"
    assert normalize_job_id("urn:li:jobPosting:4461000002") == "4461000002"
    assert normalize_job_id("https://www.linkedin.com/jobs/view/4461000003/?trk=x") == "4461000003"


def test_aria_label_fallback_parses_title_and_company():
    assert parse_aria_label("with verification Senior Data Engineer .") == (
        "Senior Data Engineer",
        "",
    )
    assert parse_aria_label("Payroll Clerk at TempShop") == ("Payroll Clerk", "TempShop")
    assert parse_aria_label("Easy Apply to Data Platform Engineer at Initech") == (
        "Data Platform Engineer",
        "Initech",
    )
    assert parse_aria_label("Easy Apply") == ("", "")


def test_fixture_cards_expose_title_company_and_easy_apply():
    cards = {card.job_id: card for card in parse_search_cards(FIXTURE.read_text(encoding="utf-8"))}
    easy = cards["4461000001"]
    assert easy.title == "Senior Data Engineer"
    assert easy.company == "Acme Analytics"
    assert easy.apply_kind == APPLY_KIND_EASY
    intern = cards["4461000002"]
    assert intern.title == "Data Engineer Intern"
    assert intern.apply_kind == APPLY_KIND_EASY
    assert cards["4461000008"].title == "Payroll Clerk"
    assert cards["4461000008"].company == "TempShop"
    assert cards["4461000009"].title == ""
    assert cards["4461000010"].apply_kind == APPLY_KIND_EASY


def test_list_side_matching_does_not_open_junk(monkeypatch):
    import config

    monkeypatch.setattr(config, "blacklist", ["EPAM Anywhere"])
    monkeypatch.setattr(config, "blackListTitles", ["intern", "staffing"])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(
        config,
        "onlyApplyTitles",
        ["data engineer", "data platform", "etl", "sql developer"],
    )
    cards = parse_search_cards(FIXTURE.read_text(encoding="utf-8"))
    allowed = jobs_allowed_to_open(cards, applied_ids={"4461000007"})
    assert [card.job_id for card in allowed] == ["4461000001", "4461000010"]

    by_id = {card.job_id: card for card in cards}
    assert card_skip_decision(by_id["4461000002"]) == ("skipped_filter", SKIP_TITLE_FILTER)
    assert card_skip_decision(by_id["4461000003"]) == ("skipped_filter", SKIP_TITLE_FILTER)
    assert card_skip_decision(by_id["4461000004"]) == ("skipped_filter", SKIP_TITLE_FILTER)
    assert card_skip_decision(by_id["4461000005"]) == ("skipped_filter", SKIP_TITLE_FILTER)
    assert card_skip_decision(by_id["4461000006"]) == ("failed", SKIP_NO_EASY_APPLY)
    assert card_skip_decision(by_id["4461000007"]) == ("already_applied", SKIP_ALREADY_APPLIED)
    assert card_skip_decision(by_id["4461000008"]) == ("skipped_filter", SKIP_TITLE_FILTER)
    assert card_skip_decision(by_id["4461000009"]) == ("skipped_filter", SKIP_UNKNOWN_CARD)
    assert card_skip_decision(by_id["4461000011"])[0] == "failed"


def test_recorded_failed_and_fit_jobs_are_not_reopened():
    failed = SearchCard(job_id="1", title="Engineer", company="Acme", apply_kind="easy_apply")
    assert card_skip_decision(failed, stored_status="failed") == (
        "failed",
        "Already recorded as failed",
    )
    fit = SearchCard(job_id="2", title="Engineer", company="Acme", apply_kind="easy_apply")
    assert card_skip_decision(fit, stored_status="skipped_fit")[0] == "skipped_fit"


def test_store_applied_skips_without_opening_matching_title(monkeypatch):
    import config

    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blackListTitles", [])
    monkeypatch.setattr(config, "blacklist", [])
    card = SearchCard(
        job_id="4461000001",
        title="Senior Data Engineer",
        company="Acme Analytics",
        apply_kind=APPLY_KIND_EASY,
    )
    assert card_skip_decision(card, applied_in_store=True) == (
        "already_applied",
        SKIP_ALREADY_APPLIED,
    )


def test_empty_card_uses_container_attributes_not_unknown_open():
    html = """
    <li data-occludable-job-id="4461999999">
      <div class="job-card-container" data-job-id="4461999999"></div>
    </li>
    """
    card = parse_search_card(html, "4461999999")
    assert card.title == ""
    assert card_skip_decision(card) == ("skipped_filter", SKIP_UNKNOWN_CARD)
    filled = apply_card_fallbacks(
        card,
        aria_labels=["Senior Data Engineer at Hidden Corp"],
        extra_class="job-card-container__apply-method",
        extra_text="Easy Apply",
        extra_job_id="4461999999",
    )
    assert filled.title == "Senior Data Engineer"
    assert filled.company == "Hidden Corp"
    assert filled.apply_kind == APPLY_KIND_EASY
    assert card_skip_decision(filled) is None


def test_occluded_card_without_metadata_is_not_opened():
    card = SearchCard(job_id="4461000099", title="", company="", apply_kind=APPLY_KIND_MISSING)
    assert card_skip_decision(card) == ("skipped_filter", SKIP_UNKNOWN_CARD)


def test_should_skip_job_wrapper_matches_card_filter(monkeypatch):
    import config

    monkeypatch.setattr(config, "blacklist", ["EPAM Anywhere"])
    monkeypatch.setattr(config, "blackListTitles", ["intern", "junior"])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer", "sql developer"])
    assert Linkedin.shouldSkipJob("Junior Data Engineer", "Acme") is True
    assert Linkedin.shouldSkipJob("Senior Data Engineer", "Acme") is False
    assert Linkedin.shouldSkipJob("", "Acme") is False


class _FakeDriver:
    def execute_script(self, *args, **kwargs):
        return None

    def get(self, url):
        raise AssertionError("search-card skip must not open " + str(url))


class _FakeOffer:
    def __init__(self, html: str, job_id: str):
        self._html = html
        self._job_id = job_id

    def get_attribute(self, name: str):
        if name == "outerHTML":
            return self._html
        if name in {"data-occludable-job-id", "data-job-id"}:
            return self._job_id
        if name == "aria-label":
            return ""
        if name == "class":
            return "scaffold-layout__list-item"
        return ""

    @property
    def text(self) -> str:
        return "Data Engineer Intern Acme Analytics Easy Apply"

    def find_elements(self, *args, **kwargs):
        return []


def test_inspect_search_card_skips_store_applied_without_dom(tmp_path):
    from linkedin_easy_apply.store import Store

    store = Store(str(tmp_path / "assistant.sqlite"))
    store.upsert_job(
        "4461000001",
        title="Senior Data Engineer",
        company="Acme Analytics",
        status="applied",
        url="https://www.linkedin.com/jobs/view/4461000001",
    )
    bot = Linkedin.__new__(Linkedin)
    bot.store = store
    bot.driver = _FakeDriver()

    class BoomOffer(_FakeOffer):
        def get_attribute(self, name: str):
            if name == "data-occludable-job-id":
                return "4461000001"
            raise AssertionError("store-applied skip must not read card HTML")

    card, skip = bot.inspect_search_card(BoomOffer("", "4461000001"))
    assert card.source == "store"
    assert skip == ("already_applied", SKIP_ALREADY_APPLIED)


def test_onsite_card_is_skipped_when_remote_hybrid_only(monkeypatch):
    import config

    monkeypatch.setattr(config, "remote", ["Remote", "Hybrid"])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blackListTitles", [])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    remote = SearchCard(
        job_id="1",
        title="Senior Data Engineer",
        company="Acme",
        location="United States (Remote)",
        apply_kind=APPLY_KIND_EASY,
    )
    onsite = SearchCard(
        job_id="2",
        title="Senior Data Engineer",
        company="Acme",
        location="Austin, Texas, United States (On-site)",
        apply_kind=APPLY_KIND_EASY,
    )
    unknown = SearchCard(
        job_id="3",
        title="Senior Data Engineer",
        company="Acme",
        location="United States",
        apply_kind=APPLY_KIND_EASY,
    )
    assert card_skip_decision(remote) is None
    assert card_skip_decision(onsite) == ("skipped_filter", SKIP_WORKPLACE)
    assert card_skip_decision(unknown) is None
    assert should_skip_workplace("On-site") is True
    assert should_skip_workplace("Hybrid") is False
    assert jobs_allowed_to_open([remote, onsite, unknown]) == [remote, unknown]


def test_job_identity_changed_only_when_page_differs_from_card():
    card = SearchCard(title="Senior Data Engineer", company="Acme")
    assert Linkedin.job_identity_changed(card, "Senior Data Engineer", "Acme") is False
    assert Linkedin.job_identity_changed(card, "Staffing Recruiter", "Acme") is True
    assert Linkedin.job_identity_changed(card, "Senior Data Engineer", "TempShop") is True


def test_inspect_search_card_skips_intern_without_opening(monkeypatch):
    import config

    monkeypatch.setattr(config, "blackListTitles", ["intern", "staffing"])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    intern_html = """
    <li data-occludable-job-id="4461000002">
      <div class="job-card-container" data-job-id="4461000002">
        <a class="job-card-list__title--link" href="/jobs/view/4461000002/">
          <strong>Data Engineer Intern</strong>
        </a>
        <span class="job-card-container__primary-description">Acme Analytics</span>
        <span class="job-card-container__apply-method">Easy Apply</span>
      </div>
    </li>
    """
    bot = Linkedin.__new__(Linkedin)
    bot.store = None
    bot.driver = _FakeDriver()
    card, skip = bot.inspect_search_card(_FakeOffer(intern_html, "4461000002"))
    assert card.title == "Data Engineer Intern"
    assert skip == ("skipped_filter", SKIP_TITLE_FILTER)


def test_semantic_card_reads_title_company_location_and_easy_apply():
    card = parse_semantic_card(
        [
            "Selected, Sr. Data Engineer I (Verified job) Sr. Data Engineer I",
            "iHerb",
            "United States (Remote)",
            "Viewed",
            "·",
            "Easy Apply",
        ],
        job_id="4440054893",
    )
    assert card.title == "Sr. Data Engineer I"
    doubled = parse_semantic_card(
        ["Selected, Data Engineer Data Engineer", "Temu", "United States (Remote)", "Easy Apply"],
        job_id="4475913505",
    )
    assert doubled.title == "Data Engineer"
    assert doubled.company == "Temu"
    assert card.company == "iHerb"
    assert card.location == "United States (Remote)"
    assert card.apply_kind == APPLY_KIND_EASY
    assert card.job_id == "4440054893"
    assert card.source == "semantic"
    assert card.snippet == ""
    assert card_skip_decision(card) is None


def test_semantic_title_filter_runs_without_a_job_id(monkeypatch):
    import config

    monkeypatch.setattr(config, "blackListTitles", ["intern"])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(config, "remote", ["Remote", "Hybrid"])
    card = parse_semantic_card(
        [
            "Data Engineer Intern (Verified job) Data Engineer Intern",
            "Acme",
            "United States (Remote)",
            "Easy Apply",
        ]
    )
    assert card.job_id == ""
    assert card_skip_decision(card) == ("skipped_filter", SKIP_TITLE_FILTER)


def test_prepare_semantic_card_clicks_only_eligible_cards(monkeypatch):
    import config

    monkeypatch.setattr(config, "blackListTitles", ["intern"])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(config, "remote", ["Remote", "Hybrid"])

    class _UrlDriver:
        def __init__(self):
            self.url = "https://www.linkedin.com/jobs/search-results/?currentJobId=111"
            self.clicks = []

        def execute_script(self, _script, *args):
            self.clicks.append(args)
            self.url = "https://www.linkedin.com/jobs/search-results/?currentJobId=4469337649"
            return "clicked"

        @property
        def current_url(self):
            return self.url

    bot = Linkedin.__new__(Linkedin)
    bot.store = None
    bot.driver = _UrlDriver()
    intern, intern_skip = bot.prepare_semantic_card(
        4,
        {
            "paras": [
                "Data Engineer Intern (Verified job) Data Engineer Intern",
                "Acme",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "",
        },
    )
    assert intern.title == "Data Engineer Intern"
    assert intern_skip == ("skipped_filter", SKIP_TITLE_FILTER)
    assert bot.driver.clicks == []

    selected, selected_skip = bot.prepare_semantic_card(
        0,
        {
            "paras": [
                "Selected, Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "4440054893",
        },
    )
    assert selected_skip is None
    assert selected.job_id == "4440054893"
    assert bot.driver.clicks == []

    opened, opened_skip = bot.prepare_semantic_card(
        1,
        {
            "paras": [
                "Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "",
        },
    )
    assert opened_skip is None
    assert opened.job_id == "4469337649"
    assert bot.driver.clicks == [(1, "")]


def test_prepare_semantic_card_does_not_reopen_recorded_jobs(monkeypatch):
    import config

    monkeypatch.setattr(config, "blackListTitles", [])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(config, "remote", ["Remote", "Hybrid"])

    class _Store:
        def get_job(self, job_id):
            if job_id == "4440054893":
                return {"status": "needs_review", "title": "Senior Data Engineer"}
            if job_id == "4469337649":
                return {"status": "failed", "title": "Senior Data Engineer"}
            return None

    class _UrlDriver:
        def __init__(self):
            self.url = "https://www.linkedin.com/jobs/search-results/?currentJobId=111"
            self.clicks = []

        def execute_script(self, _script, *args):
            self.clicks.append(args)
            self.url = "https://www.linkedin.com/jobs/search-results/?currentJobId=4469337649"
            return "clicked"

        @property
        def current_url(self):
            return self.url

    bot = Linkedin.__new__(Linkedin)
    bot.store = _Store()
    bot.driver = _UrlDriver()
    recorded, recorded_skip = bot.prepare_semantic_card(
        0,
        {
            "paras": [
                "Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "4440054893",
        },
    )
    assert recorded.job_id == "4440054893"
    assert recorded_skip == ("needs_review", "Already recorded as needs_review")
    assert bot.driver.clicks == []

    revealed, revealed_skip = bot.prepare_semantic_card(
        1,
        {
            "paras": [
                "Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "",
        },
    )
    assert revealed.job_id == "4469337649"
    assert revealed_skip == ("failed", "Already recorded as failed")
    assert bot.driver.clicks == [(1, "")]


def test_prepare_semantic_card_skips_when_click_does_not_reveal_id(monkeypatch):
    import config
    import linkedin

    monkeypatch.setattr(config, "blackListTitles", [])
    monkeypatch.setattr(config, "onlyApplyTitles", ["data engineer"])
    monkeypatch.setattr(config, "blacklist", [])
    monkeypatch.setattr(config, "onlyApply", [""])
    monkeypatch.setattr(config, "remote", ["Remote", "Hybrid"])
    clock = iter([0, 0, 10])
    monkeypatch.setattr(linkedin.time, "time", lambda: next(clock))
    monkeypatch.setattr(linkedin.time, "sleep", lambda _seconds: None)

    class _StuckDriver:
        current_url = "https://www.linkedin.com/jobs/search-results/?currentJobId=111"

        def execute_script(self, *_args):
            return "clicked"

    bot = Linkedin.__new__(Linkedin)
    bot.store = None
    bot.driver = _StuckDriver()
    card, skip = bot.prepare_semantic_card(
        2,
        {
            "paras": [
                "Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
                "United States (Remote)",
                "Easy Apply",
            ],
            "job_id": "",
        },
    )
    assert card.job_id == ""
    assert skip == ("skipped_filter", SKIP_NO_JOB_ID)


def test_semantic_page_signature_keeps_same_title_at_different_companies():
    first = [
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "iHerb"]},
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "Quantiphi"]},
    ]
    second = [
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "OtherCo"]},
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "Quantiphi"]},
    ]
    repeated = [
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "iHerb"]},
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "Quantiphi"]},
    ]
    assert Linkedin._semantic_page_signature(first) != Linkedin._semantic_page_signature(second)
    assert Linkedin._semantic_page_signature(first) == Linkedin._semantic_page_signature(repeated)
    selected_moved = [
        {"paras": ["Senior Data Engineer (Verified job) Senior Data Engineer", "iHerb"]},
        {
            "paras": [
                "Selected, Senior Data Engineer (Verified job) Senior Data Engineer",
                "Quantiphi",
            ]
        },
    ]
    assert Linkedin._semantic_page_signature(first) == Linkedin._semantic_page_signature(selected_moved)
