import React from 'react';
import { BrowserRouter as Router, Route, Switch } from 'react-router-dom';
import Dashboard from './components/Dashboard';
import Terminal from './components/Terminal';
import ActivityHistory from './components/ActivityHistory';
import SystemStatus from './components/SystemStatus';

function App() {
  return (
    <Router>
      <div className="app">
        <aside className="sidebar">
          <nav>
            <ul>
              <li><a href="/">Dashboard</a></li>
              <li><a href="/terminal">Terminal</a></li>
              <li><a href="/activity">Activity History</a></li>
              <li><a href="/status">System Status</a></li>
            </ul>
          </nav>
        </aside>
        <main>
          <Switch>
            <Route path="/" exact component={Dashboard} />
            <Route path="/terminal" component={Terminal} />
            <Route path="/activity" component={ActivityHistory} />
            <Route path="/status" component={SystemStatus} />
          </Switch>
        </main>
      </div>
    </Router>
  );
}

export default App;