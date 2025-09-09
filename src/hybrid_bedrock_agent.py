import boto3
import json
import os
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from datetime import datetime

@dataclass
class MarketData:
    symbol: str
    price: float
    volume: int
    indicators: Dict[str, float]
    bars: list  # Recent OHLCV data

@dataclass
class TradingSignal:
    symbol: str
    side: str  # 'long' or 'short'
    entry: float
    stop_loss: float
    take_profits: list
    confidence: float
    reasoning: str
    position_size_pct: float

class HybridBedrockTradingAgent:
    """
    Hybrid agent that uses:
    - Real AWS Bedrock for AI inference
    - LocalStack for S3 storage, SQS alerts, etc.
    """
    
    def __init__(self, region: str = None):
        self.region = region or os.getenv('AWS_REGION', 'us-east-1')
        self.model_id = os.getenv('BEDROCK_MODEL_ID', 'anthropic.claude-3-sonnet-20240229-v1:0')
        self.use_localstack = os.getenv('USE_LOCALSTACK', 'false').lower() == 'true'
        
        # Real Bedrock client (always uses real AWS)
        self.bedrock = boto3.client(
            'bedrock-runtime',
            region_name=self.region,
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
        )
        
        # LocalStack clients for other services
        if self.use_localstack:
            localstack_endpoint = os.getenv('LOCALSTACK_ENDPOINT', 'http://localhost:4566')
            
            self.s3_client = boto3.client(
                's3',
                endpoint_url=localstack_endpoint,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                region_name=self.region
            )
            
            self.sqs_client = boto3.client(
                'sqs',
                endpoint_url=localstack_endpoint,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                region_name=self.region
            )
            
            self.s3_bucket = os.getenv('S3_BUCKET_NAME', 'trading-data-bucket')
            self.sqs_queue_url = os.getenv('SQS_QUEUE_URL', f'{localstack_endpoint}/000000000000/trading-alerts')
            
            print(f"🏠 LocalStack services initialized - Endpoint: {localstack_endpoint}")
        
        print(f"☁️ Hybrid Bedrock Agent initialized - Real AI: {self.region}, LocalStack: {self.use_localstack}")
    
    async def analyze_market_data(self, market_data: MarketData) -> Optional[TradingSignal]:
        """Use real Bedrock to analyze market data and generate trading signals"""
        
        prompt = self._create_analysis_prompt(market_data)
        
        try:
            # Store analysis request in LocalStack S3 for audit
            if self.use_localstack:
                await self._store_analysis_request(market_data, prompt)
            
            # Use real Bedrock for AI inference
            # Use different API format based on model
            if self.model_id.startswith('amazon.nova'):
                body = {
                    "messages": [
                        {
                            "role": "user",
                            "content": [{"text": prompt}]
                        }
                    ],
                    "inferenceConfig": {"max_new_tokens": 1000}
                }
            else:
                body = {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 1000,
                    "messages": [
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ]
                }
            
            response = self.bedrock.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            
            result = json.loads(response['body'].read())
            
            # Parse response based on model
            if self.model_id.startswith('amazon.nova'):
                analysis = result['output']['message']['content'][0]['text']
            else:
                analysis = result['content'][0]['text']
            
            signal = self._parse_signal_response(analysis, market_data.symbol)
            
            # Store analysis result in LocalStack S3
            if self.use_localstack and signal:
                await self._store_analysis_result(signal, analysis)
            
            return signal
            
        except Exception as e:
            print(f"Bedrock analysis error: {e}")
            return None
    
    async def _store_analysis_request(self, market_data: MarketData, prompt: str):
        """Store analysis request in LocalStack S3 for audit trail"""
        try:
            timestamp = datetime.utcnow().isoformat()
            key = f"analysis-requests/{market_data.symbol}/{timestamp}.json"
            
            request_data = {
                'symbol': market_data.symbol,
                'timestamp': timestamp,
                'market_data': {
                    'price': market_data.price,
                    'volume': market_data.volume,
                    'indicators': market_data.indicators
                },
                'prompt': prompt
            }
            
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=key,
                Body=json.dumps(request_data, indent=2),
                ContentType='application/json'
            )
            
        except Exception as e:
            print(f"Error storing analysis request: {e}")
    
    async def _store_analysis_result(self, signal: TradingSignal, analysis: str):
        """Store analysis result in LocalStack S3"""
        try:
            timestamp = datetime.utcnow().isoformat()
            key = f"analysis-results/{signal.symbol}/{timestamp}.json"
            
            result_data = {
                'signal': {
                    'symbol': signal.symbol,
                    'side': signal.side,
                    'entry': signal.entry,
                    'stop_loss': signal.stop_loss,
                    'take_profits': signal.take_profits,
                    'confidence': signal.confidence,
                    'reasoning': signal.reasoning,
                    'position_size_pct': signal.position_size_pct
                },
                'raw_analysis': analysis,
                'timestamp': timestamp
            }
            
            self.s3_client.put_object(
                Bucket=self.s3_bucket,
                Key=key,
                Body=json.dumps(result_data, indent=2),
                ContentType='application/json'
            )
            
        except Exception as e:
            print(f"Error storing analysis result: {e}")
    
    async def send_alert_to_queue(self, signal: TradingSignal):
        """Send trading signal alert to LocalStack SQS"""
        if not self.use_localstack:
            return
        
        try:
            alert_message = {
                'type': 'trading_signal',
                'symbol': signal.symbol,
                'side': signal.side,
                'entry': signal.entry,
                'stop_loss': signal.stop_loss,
                'take_profits': signal.take_profits,
                'confidence': signal.confidence,
                'reasoning': signal.reasoning,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            self.sqs_client.send_message(
                QueueUrl=self.sqs_queue_url,
                MessageBody=json.dumps(alert_message)
            )
            
            print(f"📨 Alert sent to SQS for {signal.symbol}")
            
        except Exception as e:
            print(f"Error sending alert to SQS: {e}")
    
    def _create_analysis_prompt(self, data: MarketData) -> str:
        """Create structured prompt for Bedrock analysis"""
        
        indicators_str = "\n".join([f"- {k}: {v}" for k, v in data.indicators.items()])
        
        return f"""
You are an expert quantitative trading analyst. Analyze the following market data and provide a trading recommendation.

MARKET DATA:
Symbol: {data.symbol}
Current Price: ${data.price}
Volume: {data.volume:,}

TECHNICAL INDICATORS:
{indicators_str}

RECENT BARS (OHLCV):
{self._format_bars(data.bars)}

ANALYSIS REQUIREMENTS:
1. Assess trend direction and strength
2. Evaluate momentum indicators
3. Check for volatility patterns
4. Identify support/resistance levels
5. Calculate risk-adjusted position sizing

RESPONSE FORMAT (JSON):
{{
    "signal": "long|short|neutral",
    "entry_price": <number>,
    "stop_loss": <number>,
    "take_profit_1": <number>,
    "take_profit_2": <number>,
    "confidence": <0.0-1.0>,
    "position_size_pct": <0.0-0.02>,
    "reasoning": "<detailed analysis>",
    "risk_factors": ["<factor1>", "<factor2>"],
    "timeframe": "1h|4h|1d"
}}

Provide ONLY the JSON response with no additional text.
"""
    
    def _format_bars(self, bars: list) -> str:
        """Format OHLCV bars for prompt"""
        if not bars:
            return "No recent bar data available"
        
        formatted = []
        for bar in bars[-5:]:  # Last 5 bars
            formatted.append(f"O:{bar['open']:.2f} H:{bar['high']:.2f} L:{bar['low']:.2f} C:{bar['close']:.2f} V:{bar['volume']:,}")
        
        return "\n".join(formatted)
    
    def _parse_signal_response(self, response: str, symbol: str) -> Optional[TradingSignal]:
        """Parse Bedrock response into TradingSignal"""
        try:
            # Extract JSON from response
            start = response.find('{')
            end = response.rfind('}') + 1
            json_str = response[start:end]
            
            data = json.loads(json_str)
            
            if data.get('signal') == 'neutral':
                return None
            
            return TradingSignal(
                symbol=symbol,
                side=data['signal'],
                entry=float(data['entry_price']),
                stop_loss=float(data['stop_loss']),
                take_profits=[float(data['take_profit_1']), float(data.get('take_profit_2', data['take_profit_1']))],
                confidence=float(data['confidence']),
                reasoning=data['reasoning'],
                position_size_pct=float(data['position_size_pct'])
            )
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            print(f"Error parsing Bedrock response: {e}")
            return None

    async def validate_signal(self, signal: TradingSignal, market_data: MarketData) -> Dict[str, Any]:
        """Use Bedrock to validate and enhance signal with risk analysis"""
        
        validation_prompt = f"""
Validate this trading signal for risk management:

SIGNAL:
Symbol: {signal.symbol}
Side: {signal.side}
Entry: ${signal.entry}
Stop Loss: ${signal.stop_loss}
Take Profits: {signal.take_profits}
Position Size: {signal.position_size_pct:.1%}

CURRENT MARKET:
Price: ${market_data.price}
Volume: {market_data.volume:,}

VALIDATION CHECKS:
1. Risk/Reward ratio (minimum 1:2)
2. Stop loss distance (2-4% from entry)
3. Position sizing (max 2% account risk)
4. Market conditions suitability
5. Liquidity assessment

Respond with JSON:
{{
    "valid": true/false,
    "risk_reward_ratio": <number>,
    "account_risk_pct": <number>,
    "warnings": ["<warning1>", "<warning2>"],
    "adjustments": {{
        "stop_loss": <adjusted_price>,
        "position_size_pct": <adjusted_size>
    }}
}}
"""
        
        try:
            # Use different API format based on model
            if self.model_id.startswith('amazon.nova'):
                body = {
                    "messages": [
                        {
                            "role": "user",
                            "content": [{"text": validation_prompt}]
                        }
                    ],
                    "inferenceConfig": {"max_new_tokens": 500}
                }
            else:
                body = {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 500,
                    "messages": [{"role": "user", "content": validation_prompt}]
                }
            
            response = self.bedrock.invoke_model(
                modelId=self.model_id,
                body=json.dumps(body)
            )
            
            result = json.loads(response['body'].read())
            
            # Parse response based on model
            if self.model_id.startswith('amazon.nova'):
                validation_text = result['output']['message']['content'][0]['text']
            else:
                validation_text = result['content'][0]['text']
            
            # Parse validation JSON
            start = validation_text.find('{')
            end = validation_text.rfind('}') + 1
            validation_data = json.loads(validation_text[start:end])
            
            return validation_data
            
        except Exception as e:
            print(f"Signal validation error: {e}")
            return {"valid": False, "warnings": ["Validation failed"]}

    async def get_stored_analyses(self, symbol: str, limit: int = 10) -> List[Dict]:
        """Retrieve stored analyses from LocalStack S3"""
        if not self.use_localstack:
            return []
        
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.s3_bucket,
                Prefix=f"analysis-results/{symbol}/",
                MaxKeys=limit
            )
            
            analyses = []
            for obj in response.get('Contents', []):
                obj_response = self.s3_client.get_object(
                    Bucket=self.s3_bucket,
                    Key=obj['Key']
                )
                analysis_data = json.loads(obj_response['Body'].read())
                analyses.append(analysis_data)
            
            return sorted(analyses, key=lambda x: x['timestamp'], reverse=True)
            
        except Exception as e:
            print(f"Error retrieving stored analyses: {e}")
            return []