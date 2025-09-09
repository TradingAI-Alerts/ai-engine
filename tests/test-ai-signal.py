#!/usr/bin/env python3
"""Quick test of AI signal generation"""

import asyncio
import sys
import os
sys.path.append('./strategy-engine')

from hybrid_bedrock_agent import HybridBedrockTradingAgent, MarketData

async def test_ai_signal():
    # Set environment variables
    os.environ['BEDROCK_MODEL_ID'] = 'amazon.nova-pro-v1:0'
    os.environ['AWS_REGION'] = 'us-east-1'
    
    # Create AI agent
    agent = HybridBedrockTradingAgent()
    
    # Sample market data
    market_data = MarketData(
        symbol="TSLA",
        price=245.50,
        volume=2500000,
        indicators={
            "ema_20": 243.20,
            "ema_50": 240.80,
            "rsi_14": 62.5,
            "atr_14": 8.15,
            "macd": 1.25,
            "bb_upper": 250.00,
            "bb_lower": 238.00,
            "volume_sma": 2200000
        },
        bars=[
            {"open": 242.00, "high": 247.00, "low": 241.50, "close": 245.50, "volume": 2500000},
            {"open": 240.50, "high": 243.00, "low": 239.80, "close": 242.00, "volume": 2100000},
            {"open": 238.80, "high": 241.50, "low": 237.00, "close": 240.50, "volume": 2800000}
        ]
    )
    
    print("🤖 Generating AI trading signal...")
    print(f"📊 Analyzing: {market_data.symbol} @ ${market_data.price}")
    
    # Generate signal
    signal = await agent.analyze_market_data(market_data)
    
    if signal:
        print("\n✅ AI Signal Generated:")
        print(f"   Symbol: {signal.symbol}")
        print(f"   Side: {signal.side.upper()}")
        print(f"   Entry: ${signal.entry}")
        print(f"   Stop Loss: ${signal.stop_loss}")
        print(f"   Take Profits: {signal.take_profits}")
        print(f"   Confidence: {signal.confidence:.1%}")
        print(f"   Position Size: {signal.position_size_pct:.1%}")
        print(f"   Reasoning: {signal.reasoning[:200]}...")
        
        # Validate signal
        validation = await agent.validate_signal(signal, market_data)
        print(f"\n🔍 Validation: {'✅ VALID' if validation.get('valid') else '❌ INVALID'}")
        if validation.get('warnings'):
            print(f"   Warnings: {validation['warnings']}")
            
    else:
        print("❌ No signal generated")

if __name__ == "__main__":
    asyncio.run(test_ai_signal())