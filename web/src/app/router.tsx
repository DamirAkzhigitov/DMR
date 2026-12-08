import { Link, Route, Routes } from 'react-router'
import { modules } from '@/modules'
import { NavWhen, type NavItem } from '@/shared/module'
import { shellCopy } from './copy'

export function visibleNav(signedIn: boolean): NavItem[] {
  return modules.flatMap((module) =>
    (module.nav ?? []).filter((item) => {
      if (item.when === NavWhen.Always) return true
      if (item.when === NavWhen.Guest) return !signedIn
      return signedIn
    })
  )
}

export function AppRoutes() {
  return (
    <Routes>
      {modules.flatMap((module) =>
        module.routes.map((route) => (
          <Route key={route.path} path={route.path} element={route.element} />
        ))
      )}
      <Route
        path="*"
        element={
          <section className="panel">
            <h1>{shellCopy.notFound}</h1>
            <Link to="/">{shellCopy.home}</Link>
          </section>
        }
      />
    </Routes>
  )
}
