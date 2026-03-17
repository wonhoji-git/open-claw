/**
 * TradingView Webhook 수신 서버
 * 김직선 전략 신호 수신 및 MT5 주문 전달
 */

const http = require('http');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

// 설정
const PORT = process.env.PORT || 3000;
const WEBHOOK_SECRET = process.env.WEBHOOK_SECRET || 'your-secret-key';
const LOG_DIR = path.join(__dirname, '../../logs');

// 로그 디렉토리 생성
if (!fs.existsSync(LOG_DIR)) {
    fs.mkdirSync(LOG_DIR, { recursive: true });
}

// 신호 큐 (MT5 연동 전 임시 저장)
const signalQueue = [];

// 로깅 함수
function log(level, message, data = {}) {
    const timestamp = new Date().toISOString();
    const logEntry = { timestamp, level, message, ...data };
    console.log(JSON.stringify(logEntry));
    
    // 파일 로그
    const logFile = path.join(LOG_DIR, `signals-${new Date().toISOString().split('T')[0]}.jsonl`);
    fs.appendFileSync(logFile, JSON.stringify(logEntry) + '\n');
}

// 웹훅 검증
function verifyWebhook(body, signature) {
    const hash = crypto.createHmac('sha256', WEBHOOK_SECRET)
        .update(body)
        .digest('hex');
    return hash === signature;
}

// TradingView 신호 파싱
function parseSignal(body) {
    try {
        const data = JSON.parse(body);
        return {
            symbol: data.ticker || data.symbol,
            action: data.action, // 'long' or 'short'
            price: parseFloat(data.price || data.close),
            stopLoss: parseFloat(data.stop_loss || data.sl),
            takeProfit: parseFloat(data.take_profit || data.tp),
            timestamp: data.time || new Date().toISOString(),
            strategy: data.strategy || 'kimjiksun_wb'
        };
    } catch (e) {
        log('error', 'Signal parsing failed', { error: e.message, body });
        return null;
    }
}

// 리스크 검증
function validateRisk(signal) {
    const errors = [];
    
    if (!signal.symbol) errors.push('Symbol missing');
    if (!['long', 'short'].includes(signal.action)) errors.push('Invalid action');
    if (!signal.price || signal.price <= 0) errors.push('Invalid price');
    if (!signal.stopLoss) errors.push('Stop loss missing');
    if (!signal.takeProfit) errors.push('Take profit missing');
    
    // 손익비 검증 (최소 1:3)
    const risk = Math.abs(signal.price - signal.stopLoss);
    const reward = Math.abs(signal.takeProfit - signal.price);
    const rr = reward / risk;
    
    if (rr < 3) {
        errors.push(`RR ratio too low: ${rr.toFixed(2)}`);
    }
    
    return errors.length === 0 ? null : errors;
}

// 신호 처리
async function processSignal(signal) {
    log('info', 'Processing signal', { signal });
    
    // 리스크 검증
    const errors = validateRisk(signal);
    if (errors) {
        log('warn', 'Signal rejected - risk validation failed', { errors, signal });
        return { success: false, errors };
    }
    
    // 신호 큐에 추가
    signalQueue.push({
        ...signal,
        id: crypto.randomBytes(8).toString('hex'),
        status: 'pending',
        createdAt: new Date().toISOString()
    });
    
    log('info', 'Signal queued', { 
        queueLength: signalQueue.length,
        signal 
    });
    
    // TODO: MT5 연동 시 여기서 주문 실행
    // await executeMT5Order(signal);
    
    return { success: true, signal };
}

// HTTP 서버
const server = http.createServer(async (req, res) => {
    // Health check
    if (req.method === 'GET' && req.url === '/health') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ 
            status: 'ok', 
            queueLength: signalQueue.length,
            uptime: process.uptime()
        }));
        return;
    }
    
    // 신호 조회
    if (req.method === 'GET' && req.url === '/signals') {
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ signals: signalQueue.slice(-50) }));
        return;
    }
    
    // 웹훅 수신
    if (req.method === 'POST' && req.url === '/webhook') {
        let body = '';
        
        req.on('data', chunk => {
            body += chunk.toString();
        });
        
        req.on('end', async () => {
            log('info', 'Webhook received', { 
                ip: req.socket.remoteAddress,
                bodyLength: body.length 
            });
            
            const signal = parseSignal(body);
            
            if (!signal) {
                res.writeHead(400, { 'Content-Type': 'application/json' });
                res.end(JSON.stringify({ error: 'Invalid signal format' }));
                return;
            }
            
            const result = await processSignal(signal);
            
            res.writeHead(result.success ? 200 : 400, { 
                'Content-Type': 'application/json' 
            });
            res.end(JSON.stringify(result));
        });
        
        return;
    }
    
    // 404
    res.writeHead(404, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ error: 'Not found' }));
});

server.listen(PORT, () => {
    log('info', 'Webhook server started', { port: PORT });
    console.log(`
╔═══════════════════════════════════════╗
║   김직선 트레이딩 Webhook 서버        ║
╠═══════════════════════════════════════╣
║   Port: ${PORT}                            ║
║   Health: http://localhost:${PORT}/health  ║
║   Signals: http://localhost:${PORT}/signals║
║   Webhook: POST /webhook              ║
╚═══════════════════════════════════════╝
    `);
});

// Graceful shutdown
process.on('SIGINT', () => {
    log('info', 'Server shutting down');
    server.close(() => process.exit(0));
});
