
import { GoogleGenAI, Type } from "@google/genai";
import { PredictionResult, StockDataPoint } from "../types";

export const analyzeStock = async (symbol: string): Promise<PredictionResult> => {
  const ai = new GoogleGenAI({ apiKey: process.env.API_KEY as string });

  const prompt = `
    Analyze the stock ${symbol}. 
    1. Retrieve the most recent 30-day historical daily stock data using Google Search.
    2. Calculate technical indicators for each day: 
       - RSI (14-day)
       - MACD (12, 26, 9)
       - Bollinger Bands (20-day, 2 std dev)
       - 5, 10, 20-day Moving Averages
    3. Act as an advanced Random Forest Regressor model. Use ALL these indicators as features (close, volume, return, volatility, RSI, MACD, BB, MAs) to predict the next day's closing price.
    4. Provide a detailed analysis of the current trend based on these new technical indicators.
    
    Return the result in a strict JSON format matching the schema provided.
  `;

  const response = await ai.models.generateContent({
    model: "gemini-3-flash-preview",
    contents: prompt,
    config: {
      tools: [{ googleSearch: {} }],
      responseMimeType: "application/json",
      responseSchema: {
        type: Type.OBJECT,
        properties: {
          symbol: { type: Type.STRING },
          currentPrice: { type: Type.NUMBER },
          predictedPrice: { type: Type.NUMBER },
          confidence: { type: Type.NUMBER },
          analysis: { type: Type.STRING },
          trend: { type: Type.STRING, enum: ["bullish", "bearish", "neutral"] },
          volatility: { type: Type.STRING },
          rsi: { type: Type.NUMBER },
          macd: { type: Type.NUMBER },
          bbWidth: { type: Type.STRING },
          historicalData: {
            type: Type.ARRAY,
            items: {
              type: Type.OBJECT,
              properties: {
                date: { type: Type.STRING },
                close: { type: Type.NUMBER },
                open: { type: Type.NUMBER },
                high: { type: Type.NUMBER },
                low: { type: Type.NUMBER },
                volume: { type: Type.NUMBER },
                ma5: { type: Type.NUMBER },
                ma10: { type: Type.NUMBER },
                ma20: { type: Type.NUMBER },
                rsi: { type: Type.NUMBER },
                macd: { type: Type.NUMBER },
                macdSignal: { type: Type.NUMBER },
                bbUpper: { type: Type.NUMBER },
                bbLower: { type: Type.NUMBER },
              },
              required: ["date", "close"]
            }
          }
        },
        required: ["symbol", "currentPrice", "predictedPrice", "historicalData", "analysis", "rsi", "macd"]
      }
    }
  });

  const jsonStr = response.text.trim();
  const rawData = JSON.parse(jsonStr);
  
  const groundingChunks = response.candidates?.[0]?.groundingMetadata?.groundingChunks || [];
  const sources = groundingChunks
    .filter((chunk: any) => chunk.web)
    .map((chunk: any) => ({
      title: chunk.web.title,
      uri: chunk.web.uri
    }));

  return {
    symbol: rawData.symbol,
    currentPrice: rawData.currentPrice,
    predictedPrice: rawData.predictedPrice,
    confidence: rawData.confidence || 0.88,
    analysis: rawData.analysis,
    historicalData: rawData.historicalData,
    sources: sources,
    technicalIndicators: {
      volatility: rawData.volatility || "Standard",
      trend: rawData.trend as 'bullish' | 'bearish' | 'neutral',
      rsi: rawData.rsi,
      macd: rawData.macd,
      bbWidth: rawData.bbWidth || "Normal"
    }
  };
};
