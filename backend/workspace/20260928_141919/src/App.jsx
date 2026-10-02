import React, { useState } from 'react';
import './App.css';

function App() {
  const [query, setQuery] = useState('');
  const [result, setResult] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    fetch(`https://api.example.com/query?q=${query}`)
      .then(response => response.json())
      .then(data => setResult(data.result))
      .catch(error => setResult('Error: ' + error.message));
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>Jarvis</h1>
        <form onSubmit={handleSubmit}>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask Jarvis a question..."
          />
          <button type="submit">Submit</button>
        </form>
        <p>{result}</p>
      </header>
    </div>
  );
}

export default App;