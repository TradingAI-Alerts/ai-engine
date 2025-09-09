"""
TradingAI AI Engine Service
AWS Bedrock-powered market analysis and signal generation
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

try:
    from hybrid_bedrock_agent import HybridBedrockTradingAgent, MarketData
except ImportError:
    print("Warning: hybrid_bedrock_agent not found, using mock responses")
    HybridBedrockTradingAgent = None
    MarketData = None

app = FastAPI(
    title="TradingAI AI Engine",
    description="AI-powered market analysis and trading signal generation",
    version="1.0.0"
)

class AnalysisRequest(BaseModel):
    symbol: str
    timeframe: str = "1h"
    indicators: dict = {}

class TradingSignal(BaseModel):
    symbol: str
    side: str
    entry: float
    stop_loss: float
    take_profits: list[float]
    confidence: float
    reasoning: str

@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "service": "ai-engine",
        "bedrock_available": HybridBedrockTradingAgent is not None
    }

@app.post("/analyze", response_model=TradingSignal)
async def analyze_market(request: AnalysisRequest):
    """Generate AI-powered trading signal"""
    
    if HybridBedrockTradingAgent:
        # Use real AI analysis
        try:
            agent = HybridBedrockTradingAgent()
            # Create mock market data for now
            market_data = MarketData(
                symbol=request.symbol,
                price=100.0,  # Mock price
                volume=10000,
                indicators=request.indicators or {},
                bars=[]
            )
            signal = await agent.analyze_market_data(market_data)
            
            return TradingSignal(
                symbol=signal.symbol,
                side=signal.side,
                entry=signal.entry,
                stop_loss=signal.stop_loss,
                take_profits=signal.take_profits,
                confidence=signal.confidence,
                reasoning=signal.reasoning
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"AI analysis failed: {str(e)}")
    else:
        # Mock response for development
        return TradingSignal(
            symbol=request.symbol,
            side="long",
            entry=100.0,
            stop_loss=95.0,
            take_profits=[105.0, 110.0],
            confidence=0.75,
            reasoning="Mock AI analysis for development - replace with real Bedrock integration"
        )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
