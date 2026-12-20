
export interface StockDataPoint {
  date: string;
  close: number;
  open: number;
  high: number;
  low: number;
  volume: number;
  ma5?: number;
  ma10?: number;
  ma20?: number;
  rsi?: number;
  macd?: number;
  macdSignal?: number;
  bbUpper?: number;
  bbLower?: number;
}

export interface PredictionResult {
  symbol: string;
  currentPrice: number;
  predictedPrice: number;
  confidence: number;
  analysis: string;
  historicalData: StockDataPoint[];
  sources: { title: string; uri: string }[];
  technicalIndicators: {
    volatility: string;
    trend: 'bullish' | 'bearish' | 'neutral';
    rsi: number;
    macd: number;
    bbWidth: string;
  };
}

export enum LoadingStatus {
  IDLE = 'idle',
  FETCHING = 'fetching',
  ANALYZING = 'analyzing',
  SUCCESS = 'success',
  ERROR = 'error'
}
