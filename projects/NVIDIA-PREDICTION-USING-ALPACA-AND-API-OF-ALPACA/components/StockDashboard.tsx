
import React, { useState, useEffect, useCallback } from 'react';
import { analyzeStock } from '../services/gemini';
import { PredictionResult, LoadingStatus } from '../types';
import PriceChart from './PriceChart';
import PredictionCard from './PredictionCard';

const StockDashboard: React.FC = () => {
  const [symbol, setSymbol] = useState('NVDA');
  const [searchInput, setSearchInput] = useState('NVDA');
  const [status, setStatus] = useState<LoadingStatus>(LoadingStatus.IDLE);
  const [data, setData] = useState<PredictionResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async (ticker: string) => {
    setStatus(LoadingStatus.FETCHING);
    setError(null);
    try {
      const result = await analyzeStock(ticker);
      setData(result);
      setStatus(LoadingStatus.SUCCESS);
    } catch (err: any) {
      console.error(err);
      setError(err.message || 'Failed to analyze stock data. Please try again.');
      setStatus(LoadingStatus.ERROR);
    }
  }, []);

  useEffect(() => {
    fetchData('NVDA');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchInput.trim()) {
      setSymbol(searchInput.toUpperCase());
      fetchData(searchInput.toUpperCase());
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8">
      {/* Header & Search */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-8">
        <div>
          <h1 className="text-3xl font-bold text-white mb-2">Market Intelligence</h1>
          <p className="text-slate-400">Random Forest Regressor enhanced with RSI, MACD & Bollinger Bands.</p>
        </div>

        <form onSubmit={handleSearch} className="flex gap-2">
          <div className="relative">
            <i className="fas fa-search absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"></i>
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Enter ticker (e.g. AAPL)"
              className="pl-10 pr-4 py-2 bg-slate-800 border border-slate-700 rounded-lg focus:ring-2 focus:ring-emerald-500 focus:outline-none w-full md:w-64"
            />
          </div>
          <button
            type="submit"
            disabled={status === LoadingStatus.FETCHING}
            className="px-6 py-2 bg-emerald-600 hover:bg-emerald-500 disabled:bg-slate-700 text-white font-medium rounded-lg transition-all active:scale-95"
          >
            Analyze
          </button>
        </form>
      </div>

      {status === LoadingStatus.ERROR && (
        <div className="bg-red-500/10 border border-red-500/50 text-red-400 p-4 rounded-lg mb-8 flex items-center gap-3">
          <i className="fas fa-exclamation-triangle"></i>
          <span>{error}</span>
        </div>
      )}

      {status === LoadingStatus.FETCHING ? (
        <div className="flex flex-col items-center justify-center py-20 gap-4">
          <div className="w-12 h-12 border-4 border-emerald-500/20 border-t-emerald-500 rounded-full animate-spin"></div>
          <div className="text-center">
            <p className="text-lg font-medium text-white">Advanced Feature Engineering</p>
            <p className="text-slate-400 text-sm">Calculating RSI, MACD, and Bollinger Bands for the Random Forest model...</p>
          </div>
        </div>
      ) : data ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          {/* Main Chart Panel */}
          <div className="lg:col-span-2 space-y-8">
            <div className="glass-panel p-6 rounded-2xl shadow-xl">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h2 className="text-xl font-bold text-white">{data.symbol} Prediction Model</h2>
                  <p className="text-slate-400 text-sm">Historical Data with Bollinger Bands Shadow</p>
                </div>
                <div className="flex gap-4 text-right">
                  <div>
                    <p className="text-xs text-slate-500 uppercase">Current</p>
                    <p className="text-lg font-bold text-white">${data.currentPrice.toFixed(2)}</p>
                  </div>
                </div>
              </div>
              <PriceChart data={data.historicalData} predictedPrice={data.predictedPrice} />
            </div>

            <div className="glass-panel p-6 rounded-2xl shadow-xl">
              <h3 className="text-lg font-bold text-white mb-4">Technical Breakdown</h3>
              <div className="text-slate-300 leading-relaxed whitespace-pre-wrap italic">
                "{data.analysis}"
              </div>
              
              {data.sources.length > 0 && (
                <div className="mt-6 pt-6 border-t border-slate-800">
                  <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-widest mb-3">Grounding Sources</h4>
                  <div className="flex flex-wrap gap-2">
                    {data.sources.map((src, i) => (
                      <a 
                        key={i} 
                        href={src.uri} 
                        target="_blank" 
                        rel="noopener noreferrer"
                        className="text-xs bg-slate-800 hover:bg-slate-700 text-emerald-400 px-3 py-1 rounded-full transition-colors flex items-center gap-2"
                      >
                        <i className="fas fa-external-link-alt text-[10px]"></i>
                        {src.title}
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Prediction & Indicators Panel */}
          <div className="space-y-8">
            <PredictionCard data={data} />
            
            <div className="glass-panel p-6 rounded-2xl shadow-xl">
              <h3 className="text-lg font-bold text-white mb-4">Oscillators & Indicators</h3>
              <div className="space-y-4">
                <MetricRow 
                  label="Trend Status" 
                  value={data.technicalIndicators.trend.toUpperCase()} 
                  status={data.technicalIndicators.trend === 'bullish' ? 'success' : data.technicalIndicators.trend === 'bearish' ? 'danger' : 'neutral'} 
                />
                <MetricRow 
                  label="RSI (14)" 
                  value={data.technicalIndicators.rsi.toFixed(2)} 
                  status={data.technicalIndicators.rsi > 70 ? 'danger' : data.technicalIndicators.rsi < 30 ? 'success' : 'neutral'}
                />
                <MetricRow 
                  label="MACD (12,26)" 
                  value={data.technicalIndicators.macd.toFixed(2)} 
                  status={data.technicalIndicators.macd > 0 ? 'success' : 'danger'}
                />
                <MetricRow label="BB Width" value={data.technicalIndicators.bbWidth} />
                <MetricRow label="Confidence" value={`${(data.confidence * 100).toFixed(0)}%`} status="primary" />
              </div>
            </div>

            <div className="bg-gradient-to-br from-emerald-600/20 to-cyan-600/20 border border-emerald-500/30 p-6 rounded-2xl">
              <div className="flex items-center gap-3 mb-3">
                <i className="fas fa-layer-group text-emerald-400"></i>
                <h3 className="font-bold text-white">Enhanced Features</h3>
              </div>
              <p className="text-sm text-slate-300 leading-relaxed">
                The regressor now utilizes momentum (RSI), trend strength (MACD), and volatility expansion (Bollinger Bands) to minimize Mean Absolute Error in price forecasting.
              </p>
            </div>
          </div>
        </div>
      ) : (
        <div className="text-center py-20 text-slate-500">
          <i className="fas fa-microchip text-6xl mb-4 opacity-20"></i>
          <p>Analyzing market sentiment and technical indicators...</p>
        </div>
      )}
    </div>
  );
};

interface MetricRowProps {
  label: string;
  value: string | number;
  status?: 'success' | 'danger' | 'neutral' | 'primary';
}

const MetricRow: React.FC<MetricRowProps> = ({ label, value, status }) => {
  const getStatusClass = () => {
    switch(status) {
      case 'success': return 'text-emerald-400';
      case 'danger': return 'text-rose-400';
      case 'primary': return 'text-cyan-400';
      default: return 'text-slate-100';
    }
  };

  return (
    <div className="flex justify-between items-center py-2 border-b border-slate-800 last:border-0">
      <span className="text-slate-400 text-sm">{label}</span>
      <span className={`font-semibold text-sm ${getStatusClass()}`}>{value}</span>
    </div>
  );
};

export default StockDashboard;
