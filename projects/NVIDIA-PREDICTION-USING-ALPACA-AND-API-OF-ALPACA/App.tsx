
import React, { useState } from 'react';
import StockDashboard from './components/StockDashboard';
import { LoadingStatus } from './types';

const App: React.FC = () => {
  return (
    <div className="min-h-screen flex flex-col">
      {/* Navbar */}
      <nav className="border-b border-slate-800 bg-slate-900/50 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-emerald-500 rounded-lg flex items-center justify-center neon-accent">
                <i className="fas fa-chart-line text-white text-xl"></i>
              </div>
              <span className="text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-emerald-400 to-cyan-400">
                AI Stock Oracle
              </span>
            </div>
            <div className="hidden md:block">
              <div className="flex items-baseline space-x-4 text-slate-400 text-sm">
                <span className="hover:text-white transition-colors cursor-pointer">Live Markets</span>
                <span className="hover:text-white transition-colors cursor-pointer">Predictions</span>
                <span className="hover:text-white transition-colors cursor-pointer">Portfolio</span>
              </div>
            </div>
          </div>
        </div>
      </nav>

      <main className="flex-grow">
        <StockDashboard />
      </main>

      <footer className="border-t border-slate-800 py-6 bg-slate-950 text-slate-500 text-sm text-center">
        <p>&copy; {new Date().getFullYear()} AI Stock Oracle. Powered by Gemini 3 Flash & Google Search Grounding.</p>
        <p className="mt-1 text-xs">Disclaimer: This is for educational purposes only. Not financial advice.</p>
      </footer>
    </div>
  );
};

export default App;
