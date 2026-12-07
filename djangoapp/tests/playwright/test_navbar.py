"""E2e for the app navbar: home link, responsive collapse, hide-on-scroll.

Layout.vue owns the navbar: a Home link, the superuser links (flat when
wide, folded into a native ``<details>`` Menu below 768px), the user badge
outside the collapse, and a sticky bar that slides away while scrolling
down and returns on any upward scroll.
"""

from __future__ import annotations

import re

from allauth.socialaccount.models import SocialApp
from django.conf import settings
from django.contrib.sites.models import Site
from playwright.sync_api import expect

from djangoapp.models import User
from djangoapp.tests.playwright._base import BasePlaywrightTestCase


class NavbarE2e(BasePlaywrightTestCase):
    """Navbar shape and scroll behaviour, end-to-end.

    - test_home_link_present, Home is the first nav link for a signed-in user
    - test_wide_viewport_shows_flat_links, at 1280px the superuser links render flat
    - test_narrow_viewport_collapses_links_to_menu, at 375px they fold into the Menu dropdown
    - test_narrow_viewport_anonymous_renders_no_menu, at 375px an anonymous viewer gets no Menu
    - test_escape_closes_innermost_dropdown_first, Escape closes the nested Code dropdown
      before the compact Menu (one hit each)
    - test_signin_dropdown_closes_on_outside_click_and_escape, the anonymous Sign-in
      dropdown folds on outside click and Escape (CollapsibleButton's contract)
    - test_user_badge_stays_outside_collapse, the badge button renders in narrow mode too
    - test_notification_count_links_to_notifications_page, the count is a link to the
      notifications page
    - test_navbar_hides_on_scroll_down_and_returns, scrolling down hides the bar; up restores it
    - test_user_menu_logout_flow, the user menu's logout POSTs allauth and lands signed-out
    """

    def setUp(self) -> None:
        super().setUp()
        self.admin = User.objects.create_user(
            username="navadmin", password="x", is_staff=True, is_superuser=True
        )
        self.login_as(self.admin)

    def _set_viewport(self, width: int, height: int = 800) -> None:
        """Set a non-default viewport; addCleanup restores it after the test.

        The suite shares ONE page for the whole process, so a leaked
        viewport would change every later module's layout — the restore
        runs even when the test fails.
        """
        default = self.page.viewport_size or {"width": 1280, "height": 720}
        self.page.set_viewport_size({"width": width, "height": height})
        self.addCleanup(self.page.set_viewport_size, default)

    def _goto_tall_page(self) -> None:
        """Open a page with guaranteed scroll room.

        The notifications list has no fixed height at every width, so the
        room is generated explicitly.
        """
        page = self.page
        page.goto(f"{self.live_server_url}/notifications")
        # The bar (HideOnScroll wrapper) is present on every page.
        page.wait_for_selector(".hide-on-scroll")
        # Deterministic scroll room, independent of seeded rows.
        page.evaluate("() => { document.body.style.minHeight = '3000px' }")

    def test_home_link_present(self) -> None:
        """Home is the first nav link (icon-only), before the superuser links."""
        page = self.page
        page.goto(f"{self.live_server_url}/")
        first = page.locator(".layout-navbar .nav-link").first
        expect(first).to_have_attribute("aria-label", "Home")
        expect(first).to_have_attribute("href", "/")

    def test_wide_viewport_shows_flat_links(self) -> None:
        """At desktop width Models and Users render flat; Code is a dropdown."""
        page = self.page
        self._set_viewport(1280, 800)
        page.goto(f"{self.live_server_url}/")
        page.wait_for_selector(".layout-navbar")
        expect(page.get_by_role("link", name="Models", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="Users", exact=True)).to_be_visible()
        code = page.get_by_test_id("navbar-code")
        expect(code).to_be_visible()
        code.click()
        expect(page.get_by_role("link", name="Uncommitted", exact=True)).to_be_visible()

    def test_narrow_viewport_collapses_links_to_menu(self) -> None:
        """Below the breakpoint the links fold into the Menu dropdown."""
        page = self.page
        self._set_viewport(375)
        page.goto(f"{self.live_server_url}/")
        page.wait_for_selector(".layout-navmenu")
        expect(page.get_by_role("link", name="Models", exact=True)).to_have_count(0)
        page.click(".layout-navmenu summary")
        # 6 links: Models, the Code summary, Users + the three inside Code.
        expect(page.locator(".layout-navmenu-link")).to_have_count(6)
        page.click(".layout-navmenu-link >> nth=0")
        page.wait_for_url("**/manage/models")
        # A Code link inside the Menu collapses BOTH dropdowns on navigate.
        page.go_back()
        page.click(".layout-navmenu summary")
        page.get_by_test_id("navbar-code").click()
        page.get_by_role("link", name="Uncommitted", exact=True).click()
        page.wait_for_url("**/git/uncommitted/")
        expect(page.get_by_role("link", name="Models", exact=True)).to_be_hidden()
        # The Code dropdown itself closed too (not just its parent Menu):
        # reopening the Menu shows Code collapsed — its links stay hidden.
        page.click(".layout-navmenu summary")
        expect(page.get_by_role("link", name="Models", exact=True)).to_be_visible()
        expect(page.get_by_role("link", name="Uncommitted", exact=True)).to_be_hidden()

    def test_narrow_viewport_anonymous_renders_no_menu(self) -> None:
        """At 375px an anonymous viewer gets no empty Menu.

        The compact Menu renders only when the entries slot has real
        content (Navbar's hasItems walk) — an anonymous viewer has no nav
        entries, so no Menu.
        """
        with self.anon_page() as page:
            page.set_viewport_size({"width": 375, "height": 800})
            page.goto(f"{self.live_server_url}/")
            # No login providers are configured in this suite — the
            # disabled Sign in button anchors the anonymous navbar.
            page.wait_for_selector(".layout-navbar button[disabled]")
            expect(page.locator(".layout-navmenu")).to_have_count(0)

    def test_escape_closes_innermost_dropdown_first(self) -> None:
        """Escape closes the nested Code dropdown before the compact Menu."""
        page = self.page
        self._set_viewport(375)
        page.goto(f"{self.live_server_url}/")
        page.click(".layout-navmenu summary")
        page.get_by_test_id("navbar-code").click()
        expect(page.get_by_role("link", name="Uncommitted", exact=True)).to_be_visible()
        # Hit 1: the inner Code dropdown folds; the Menu stays open.
        page.keyboard.press("Escape")
        expect(page.get_by_role("link", name="Uncommitted", exact=True)).to_be_hidden()
        expect(page.get_by_role("link", name="Models", exact=True)).to_be_visible()
        # Hit 2: the Menu folds.
        page.keyboard.press("Escape")
        expect(page.get_by_role("link", name="Models", exact=True)).to_be_hidden()

    def test_signin_dropdown_closes_on_outside_click_and_escape(self) -> None:
        """The anonymous Sign-in dropdown folds on outside click (or Escape).

        Moved from test_signin.py: the closing machinery is CollapsibleButton's
        (navbar-owned), only the provider listing stayed with the signin suite.
        """
        app = SocialApp.objects.create(
            provider="google", name="Google", client_id="client-abc", secret="secret"
        )
        app.sites.add(Site.objects.get(pk=settings.SITE_ID))
        with self.anon_page() as page:
            page.goto(f"{self.live_server_url}/")
            page.locator(".layout-signin summary").click()
            page.locator(".layout-signin-menu").wait_for(state="visible")
            # Home's signed-out notice sits well clear of the navbar dropdown.
            page.locator(".home-status-signed-out").click()
            page.locator(".layout-signin-menu").wait_for(state="hidden")
            # Escape folds it too.
            page.locator(".layout-signin summary").click()
            page.locator(".layout-signin-menu").wait_for(state="visible")
            page.keyboard.press("Escape")
            page.locator(".layout-signin-menu").wait_for(state="hidden")

    def test_user_badge_stays_outside_collapse(self) -> None:
        """The user badge button renders in narrow mode, outside the menu."""
        page = self.page
        self._set_viewport(375)
        page.goto(f"{self.live_server_url}/")
        page.wait_for_selector(".layout-user-menu")
        expect(page.locator(".notifications-badge")).to_be_visible()
        expect(page.locator(".layout-user-menu summary")).to_be_visible()

    def test_notification_count_links_to_notifications_page(self) -> None:
        """The navbar's notification count is a link to the notifications page."""
        page = self.page
        page.goto(f"{self.live_server_url}/")
        count = page.get_by_role("link", name=re.compile(r"unread notifications$"))
        expect(count).to_have_attribute("href", "/notifications")

    def test_navbar_hides_on_scroll_down_and_returns(self) -> None:
        """Scrolling down hides the navbar; scrolling up brings it back."""
        page = self.page
        self._goto_tall_page()
        expect(page.locator(".layout-navbar")).to_be_visible()
        page.evaluate("() => window.scrollTo({ top: 800, behavior: 'instant' })")
        expect(page.locator(".layout-navbar")).to_have_class(re.compile(r"hide-on-scroll-hidden"))
        page.evaluate("() => window.scrollTo({ top: 400, behavior: 'instant' })")
        expect(page.locator(".layout-navbar")).not_to_have_class(
            re.compile(r"hide-on-scroll-hidden")
        )

    def test_user_menu_logout_flow(self) -> None:
        """The user menu's Sign out POSTs allauth and lands signed-out.

        The suite's only click-through of the logout round trip: form POST
        with the CSRF token, allauth redirect to LOGOUT_REDIRECT_URL ("/"),
        signed-out home.
        """
        page = self.page
        page.goto(f"{self.live_server_url}/")
        page.wait_for_selector(".layout-user-menu")
        page.click(".layout-user-menu summary")
        page.wait_for_selector(".layout-user-menu .layout-menu-panel")
        page.click(".user-menu-logout")
        page.wait_for_url(f"{self.live_server_url}/")
        page.wait_for_selector(".home-status-signed-out")
        expect(page.locator(".layout-user-menu")).to_have_count(0)
