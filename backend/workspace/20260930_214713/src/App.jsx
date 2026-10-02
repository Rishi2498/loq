import React, { useState } from 'react';
import './App.css';

function App() {
  const [query, setQuery] = useState('');
  const [result, setResult] = useState('');

  const handleSearch = async (e) => {
    e.preventDefault();
    try {
      const response = await fetch(`https://api.example.com/search?q=${query}`);
      const data = await response.json();
      setResult(data.result);
    } catch (error) {
      setResult('Error fetching data');
    }
  };

  return (
    <div className="App">
      <header className="App-header">
        <h1>Jarvis</h1>
        <form onSubmit={handleSearch}>
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search..."
          />
          <button type="submit">Search</button>
        </form>
        <div className="result">{result}</div>
      </header>
    </div>
  );
}

export default App;