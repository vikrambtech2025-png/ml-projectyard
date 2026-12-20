
import React from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Label
} from 'recharts';
import { StockDataPoint } from '../types';

interface PriceChartProps {
  data: StockDataPoint[];
  predictedPrice: number;
}

const PriceChart: React.FC<PriceChartProps> = ({ data, predictedPrice }) => {
  const chartData = data.map(d => ({
    ...d,
    displayDate: new Date(d.date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  }));

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="bg-slate-900 border border-slate-700 p-3 rounded-lg shadow-2xl">
          <p className="text-slate-400 text-xs mb-1 font-medium">{label}</p>
          <p className="text-white font-bold text-sm">Price: ${payload.find((p: any) => p.dataKey === 'close')?.value?.toFixed(2)}</p>
          <div className="mt-2 pt-2 border-t border-slate-800 grid grid-cols-2 gap-x-4 gap-y-1">
            {payload.find((p: any) => p.dataKey === 'rsi') && (
              <p className="text-orange-400 text-[10px]">RSI: {payload.find((p: any) => p.dataKey === 'rsi')?.value?.toFixed(2)}</p>
            )}
            {payload.find((p: any) => p.dataKey === 'macd') && (
              <p className="text-purple-400 text-[10px]">MACD: {payload.find((p: any) => p.dataKey === 'macd')?.value?.toFixed(2)}</p>
            )}
          </div>
        </div>
      );
    }
    return null;
  };

  return (
    <div className="h-[400px] w-full mt-4">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData}>
          <defs>
            <linearGradient id="colorClose" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
              <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
            </linearGradient>
            <linearGradient id="colorBB" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#334155" stopOpacity={0.1}/>
              <stop offset="95%" stopColor="#334155" stopOpacity={0.1}/>
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
          <XAxis 
            dataKey="displayDate" 
            stroke="#64748b" 
            fontSize={11}
            tickLine={false}
            axisLine={false}
          />
          <YAxis 
            domain={['auto', 'auto']} 
            stroke="#64748b" 
            fontSize={11}
            tickLine={false}
            axisLine={false}
            tickFormatter={(val) => `$${val}`}
          />
          <Tooltip content={<CustomTooltip />} />
          
          {/* Bollinger Bands Area */}
          <Area
            type="monotone"
            dataKey="bbUpper"
            stroke="transparent"
            fill="#334155"
            fillOpacity={0.2}
            connectNulls
          />
          <Area
            type="monotone"
            dataKey="bbLower"
            stroke="transparent"
            fill="#0f172a"
            fillOpacity={1}
            connectNulls
          />

          <Area 
            type="monotone" 
            dataKey="close" 
            stroke="#10b981" 
            strokeWidth={3}
            fillOpacity={1} 
            fill="url(#colorClose)" 
            animationDuration={1500}
          />
          
          <ReferenceLine y={predictedPrice} stroke="#f43f5e" strokeDasharray="3 3">
            <Label value="RF Target" position="right" fill="#f43f5e" fontSize={10} fontWeight="bold" />
          </ReferenceLine>
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
};

export default PriceChart;
