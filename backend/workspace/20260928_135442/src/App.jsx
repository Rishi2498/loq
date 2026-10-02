import React from "react";
import "./App.css";

const brand = "UI for Jarvis";
const features = [
  { icon: "⚡", title: "Fast by default", text: "Optimized for instant load and smooth interactions on any screen." },
  { icon: "🎨", title: "Clean design", text: "A modern, accessible interface with a professional finish." },
  { icon: "🔒", title: "Ready to extend", text: "Modular components and a clear structure make it yours to build on." },
];

export default function App() {
  return (
    <div className="shell">
      <header className="topbar">
        <nav className="nav">
          <span className="logo">{brand.slice(0, 1)}</span>
          <span className="wordmark">{brand}</span>
          <span className="spacer" />
          <span className="pill"><i className="dot" />Operational</span>
        </nav>
      </header>

      <main className="main">
        <section className="hero">
          <span className="chip">Professionally scaffolded by LoqAI</span>
          <h1 className="hero-title">{brand}</h1>
          <p className="hero-sub">
            An intelligent, production-ready React application ready for your
            next feature.
          </p>
          <div className="actions">
            <button className="cta" type="button">Get started</button>
            <button className="ghost" type="button">View source</button>
          </div>
        </section>

        <section className="grid">
          {features.map((feature) => (
            <article className="card" key={feature.title}>
              <span className="icon">{feature.icon}</span>
              <h2>{feature.title}</h2>
              <p>{feature.text}</p>
            </article>
          ))}
        </section>
      </main>

      <footer className="footer">
        <span>Built with React + Vite · LoqAI</span>
      </footer>
    </div>
  );
}
