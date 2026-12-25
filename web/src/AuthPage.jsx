import { Logo } from './Header.jsx'

// Sign up and log in: the form beside a big picture of food, or under it on a phone.
export default function AuthPage({ title, onSubmit, children }) {
  return (
    <div className="auth">
      <picture>
        <source media="(min-width: 820px)" srcSet="/dishes/hero-tall.webp" />
        <img src="/dishes/hero-wide.webp" alt="" />
      </picture>
      <main>
        <form className="stack" onSubmit={onSubmit}>
          <Logo />
          <h1 className="page-title">{title}</h1>
          {children}
        </form>
      </main>
    </div>
  )
}
