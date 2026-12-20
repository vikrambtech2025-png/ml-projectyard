
import React from 'react';
import { PredictionResult } from '../types';

interface PredictionCardProps {
  data: PredictionResult;
}

const PredictionCard: React.FC<PredictionCardProps> = ({ data }) => {
  const diff = data.predictedPrice - data.currentPrice;
  const pctChange = (diff / data.currentPrice) * 100;
  const isUp = diff >= 0;

  return (
    <div className="glass-panel p-8 rounded-2xl shadow-xl border-t-4 border-emerald-500 relative overflow-hidden">
      <div className="absolute top-0 right-0 p-4 opacity-10">
        <i className={`fas ${isUp ? 'fa-arrow-up' : 'fa-arrow-down'} text-6xl`}></i>
      </div>
      
      <h3 className="text-slate-400 text-xs font-bold uppercase tracking-widest mb-4">Model Prediction</h3>
      
      <div className="mb-6">
        <p className="text-xs text-slate-500 mb-1">Target Closing Price</p>
        <div className="flex items-baseline gap-2">
          <span className="text-5xl font-black text-white">${data.predictedPrice.toFixed(2)}</span>
          <span className={`text-sm font-bold ${isUp ? 'text-emerald-400' : 'text-rose-400'}`}>
            {isUp ? '+' : ''}{pctChange.toFixed(2)}%
          </span>
        </div>
      </div>

      <div className="flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <div className={`w-3 h-3 rounded-full ${isUp ? 'bg-emerald-500 shadow-[0_0_8px_#10b981]' : 'bg-rose-500 shadow-[0_0_8px_#f43f5e]'}`}></div>
          <span className="text-sm font-medium text-slate-200">
            {isUp ? 'Bullish Forecast' : 'Bearish Forecast'}
          </span>
        </div>
        
        <div className="bg-slate-800/50 p-4 rounded-xl">
          <div className="flex justify-between items-center mb-2">
            <span className="text-xs text-slate-400">Model Confidence</span>
            <span className="text-xs font-bold text-white">{(data.confidence * 100).toFixed(0)}%</span>
          </div>
          <div className="w-full bg-slate-700 h-1.5 rounded-full overflow-hidden">
            <div 
              className="bg-emerald-500 h-full transition-all duration-1000" 
              style={{ width: `${data.confidence * 100}%` }}
            ></div>
          </div>
        </div>
      </div>

      <div className="mt-8 text-center">
        <button className="w-full py-3 bg-white text-slate-900 font-bold rounded-xl hover:bg-slate-100 transition-all flex items-center justify-center gap-2">
          <i className="fas fa-plus"></i>
          Add to Watchlist
        </button>
      </div>
    </div>
  );
};

export default PredictionCard;
