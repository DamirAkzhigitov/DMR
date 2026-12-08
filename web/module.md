# Web modules

The trading UI is one Vite app. Product areas are modules with the same files. The shell mounts those modules and does
not own their screens.

`*.md` is ignored in this repo. `web/module.md` is the exception, so this file stays in git.

## Layout

```text
web/src/
  app/                         # shell only: mount, layout, router
    main.tsx
    App.tsx
    router.tsx
    copy.ts                    # brand, sign-out, footer, not-found
  modules/
    index.ts                   # register every module here, in nav order
    <module>/
      index.ts                 # public door
      routes.tsx
      paths.ts                 # public URLs, when the module has any
      pages/<Module>Page.tsx   # omit only when the module has no URL yet
      components/
      hooks/
      api.ts
      types.ts
      copy.ts
      module.css               # selectors start with .module-<id>
  shared/
    api/client.ts              # fetch, CSRF, ApiError, readError
    session.tsx                # signed-in player for every module
    copy.ts                    # words shared by more than one module
    hooks/useResult.ts
    module.ts                  # AppModule and NavItem
    styles/tokens.css          # custom properties
    styles/base.css            # shell, buttons, forms, focus
web/e2e/<module>.spec.ts
```

## Rules

- Add a module by copying this folder shape, exporting `<name>Module` from `index.ts`, and adding one line to
  `src/modules/index.ts`.
- Other code imports `@/modules/<name>`. It does not import that module's `pages/`, `components/`, or `hooks/`.
- `paths.ts` and `api.ts` are leaves. They must not import pages. Cross-module links import `@/modules/<name>/paths` so
  the page barrels do not form a cycle.
- Modules import `@/shared/*`. They do not import `app/`.
- `shared/session.tsx` may import `@/modules/account/api` for sign-in state. It does not import the account barrel.
- A module with no URL yet still has `routes.tsx` exporting `[]`, and exports its widget from `index.ts`. Trading does
  this. The dashboard page renders `TradingPanel` from `@/modules/trading`.
- Each `module.css` is imported from that module's `index.ts`. Scope new rules under `.module-<id>`.
- Put a module's strings in its `copy.ts`. Words used by more than one module go in `shared/copy.ts`.
- Put unit tests next to the file they cover. Add `e2e/<module>.spec.ts` when the module has a user flow.
- Keep plain CSS with custom properties. Do not add a component library, CSS modules, or Tailwind.

## Module object

```ts
export const tradingModule = {
  id: 'trading',
  routes, // RouteObject[] from routes.tsx
  nav: [], // { to, label, primary?, when: 'always' | 'guest' | 'player' }
}
```

`app/router.tsx` renders `modules` from `src/modules/index.ts` and shows `nav` items for the current session. List
modules in the order their nav items should appear.

## Current modules

| Module        | URL                                                        | Public export besides the module object         |
| ------------- | ---------------------------------------------------------- | ----------------------------------------------- |
| `dashboard`   | `/`                                                        | `ReplayPage`                                    |
| `trading`     | none; ticket is embedded on the dashboard                  | `TradingPanel`, `TradeOrder`, `TradingSnapshot` |
| `competition` | `/leaderboard`                                             | `paths.leaderboardPath`                         |
| `profile`     | `/players/:handle`                                         | `paths.profilePath`                             |
| `account`     | `/sign-in`, `/invite`, `/join`, `/reset-request`, `/reset` | `getSession`, `accountAction`, `Session`        |

`settings` is the next module. Create it with this same shape when that screen exists. Do not add an empty module before
then.

## Add a module

1. Create `src/modules/<name>/` with `index.ts`, `routes.tsx`, `api.ts`, `types.ts`, `copy.ts`, `module.css`, `pages/`,
   `components/`, and `hooks/`.
2. Add `paths.ts` when the module owns or publishes a URL.
3. Export `<name>Module` with `id`, `routes`, and `nav`.
4. Import its CSS from `index.ts`.
5. Register it in `src/modules/index.ts`.
6. Add `e2e/<name>.spec.ts` when there is a user flow.
