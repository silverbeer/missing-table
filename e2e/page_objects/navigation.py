"""
Navigation for Missing Table: the account bar and the tab strip.

Every tab has a route (vue-router, SB-2167…SB-2174; see
docs/03-architecture/navigation.md), so a test can open any screen by its
address with ``go_to``, or click its tab like a visitor with ``click_tab``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .base_page import Component

if TYPE_CHECKING:
    from playwright.sync_api import Page

logger = logging.getLogger(__name__)

# Each tab's id (App.vue) and address (frontend/src/router/index.js TAB_PATHS).
TAB_PATHS = {
    "table": "/",
    "scores": "/fixtures",
    "match-center": "/tournaments",
    "ranking": "/rating",
    "add-match": "/add-fixture",
    "my-club": "/my-club",
    "admin": "/admin",
    "chat": "/chat",
    "profile": "/profile",
    "live": "/live",
}


class NavigationBar(Component):
    """
    Reusable navigation component.

    Handles:
    - The tab strip (signed in only): one button per tab, ``tab-<id>``
    - User authentication status and the user dropdown

    There is no mobile menu: on a phone the tab strip scrolls sideways.
    """

    # Selectors - using data-testid for stability
    NAV_CONTAINER = "[data-testid='main-nav'], nav.auth-nav"
    TABS = "nav[aria-label='Tabs']"
    TAB = "nav[aria-label='Tabs'] [data-testid='tab-{tab}']"

    # Tabs (SB-2174: these were referenced but never defined)
    LINK_HOME = TAB.format(tab="table")
    LINK_STANDINGS = TAB.format(tab="table")
    LINK_MATCHES = TAB.format(tab="scores")
    LINK_ADMIN = TAB.format(tab="admin")
    LINK_PROFILE = TAB.format(tab="profile")

    # Brand
    NAV_BRAND = "[data-testid='nav-brand']"

    # Auth elements
    LOGIN_BUTTON = "[data-testid='nav-login-button'], .login-btn"
    USER_MENU = "[data-testid='user-menu']"
    USER_DROPDOWN = "[data-testid='user-dropdown']"
    USER_NAME = "[data-testid='user-name']"
    USER_ROLE = "[data-testid='user-role']"
    DROPDOWN_MENU = "[data-testid='dropdown-menu']"
    LOGOUT_BUTTON = "[data-testid='logout-button']"
    LOADING_BAR = "[data-testid='loading-bar']"

    def __init__(self, page: Page, base_url: str = "http://localhost:8080") -> None:
        super().__init__(page)
        self.container = page.locator(self.NAV_CONTAINER)
        self.base_url = base_url.rstrip("/")

    # =========================================================================
    # Navigation Actions
    # =========================================================================

    def go_to(self, path: str) -> None:
        """Open an address directly, e.g. ``/fixtures?team=42`` or ``/admin/teams``."""
        logger.info("Opening %s", path)
        self.page.goto(f"{self.base_url}{path}")
        self.page.wait_for_load_state("networkidle")

    def click_tab(self, tab: str) -> None:
        """Click a tab by its id (``table``, ``scores``, ``admin``, ...)."""
        logger.info("Clicking the %s tab", tab)
        self.page.click(self.TAB.format(tab=tab))
        self.page.wait_for_url(f"**{TAB_PATHS[tab]}**")
        self.page.wait_for_load_state("networkidle")

    def click_home(self) -> None:
        """Open the Table (the home page)."""
        self.click_tab("table")

    def click_standings(self) -> None:
        """Open the Table."""
        self.click_tab("table")

    def click_matches(self) -> None:
        """Open Fixtures."""
        self.click_tab("scores")

    def click_admin(self) -> None:
        """Open the Admin tab."""
        self.click_tab("admin")

    def click_profile(self) -> None:
        """Open the Profile tab."""
        self.click_tab("profile")

    def click_login(self) -> None:
        """Click login button."""
        logger.info("Clicking Login button")
        self.page.click(self.LOGIN_BUTTON)

    # =========================================================================
    # User Menu Actions
    # =========================================================================

    def open_user_menu(self) -> None:
        """Open the user dropdown menu."""
        logger.info("Opening user menu")
        self.page.click(self.USER_MENU)
        self.wait_for_animation()

    def click_logout(self) -> None:
        """Click logout from user menu."""
        logger.info("Clicking Logout")
        self.open_user_menu()
        self.page.click(self.LOGOUT_BUTTON)
        self.page.wait_for_load_state("networkidle")

    # =========================================================================
    # State Queries
    # =========================================================================

    def is_logged_in(self) -> bool:
        """Check if user is logged in (user menu visible)."""
        return self.page.locator(self.USER_MENU).is_visible() or self.page.locator(self.LOGOUT_BUTTON).is_visible()

    def is_admin_visible(self) -> bool:
        """Check if the Admin tab is offered (admin or club manager signed in)."""
        return self.page.locator(self.LINK_ADMIN).is_visible()

    def get_current_nav_item(self) -> str | None:
        """The open tab's label, or None when no tab strip is shown (signed out)."""
        active = self.page.locator(f"{self.TABS} [aria-current='page']")
        if active.count() > 0:
            return active.inner_text().strip()
        return None

    def get_username(self) -> str | None:
        """Get the displayed username from nav."""
        if self.is_logged_in():
            user_menu = self.page.locator(self.USER_MENU)
            return user_menu.inner_text()
        return None
