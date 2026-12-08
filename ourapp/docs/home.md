# Home

The landing page.

## Route

- `GET /` → Inertia page `Home`, no page props (login state is the shared
  viewer prop `user`, injected by SharedPropsMiddleware).

## Behaviour

- Anonymous visitor: a login helper pointing at `ribbeanssuperuserloginlink`.
- Signed-in viewer: the placeholder — wordmark, one lead sentence, a pi
  prompt screenshot.

## Technical details

- Model: none.
- View: `views/home.py` (`router`, mounted at `/`).
- Frontend: `frontend/src/app/pages/Home.vue` (no schema of its own — the
  page reads the shared viewer props via `system/schemas/sharedProps.ts`).
- Tests: `tests/test_home_views.py` (the page's own e2e module was retired
  with the auth chrome: the anon landing elements are exercised by the
  framework e2e suite).
