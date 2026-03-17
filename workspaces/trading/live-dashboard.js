import ccxt from 'ccxt';
import blessed from 'blessed';
import contrib from 'blessed-contrib';

const screen = blessed.screen({
  smartCSR: true,
  title: '🚀 Crypto Live Dashboard'
});

const grid = new contrib.grid({ rows: 12, cols: 12, screen: screen });

// Widgets
const priceTable = grid.set(0, 0, 6, 6, contrib.table, {
  keys: true,
  label: '💰 실시간 가격 (Binance)',
  columnWidth: [12, 12, 12, 12],
  columnSpacing: 1
});

const changeTable = grid.set(0, 6, 6, 6, contrib.table, {
  keys: true,
  label: '📊 24시간 변동률',
  columnWidth: [12, 15, 15],
  columnSpacing: 1
});

const volumeBar = grid.set(6, 0, 3, 12, contrib.bar, {
  label: '📈 거래량 (24h, USD)',
  barWidth: 8,
  barSpacing: 2,
  maxHeight: 100000000
});

const log = grid.set(9, 0, 3, 12, contrib.log, {
  label: '📡 활동 로그',
  tags: true
});

const exchange = new ccxt.binance();
const symbols = ['BTC/USDT', 'ETH/USDT', 'SOL/USDT', 'BNB/USDT', 'XRP/USDT', 'ADA/USDT'];

let tickerData = {};
let updateCount = 0;

async function fetchData() {
  try {
    const tickers = await exchange.fetchTickers(symbols);
    tickerData = tickers;
    updateCount++;
    
    // Price table
    const priceRows = symbols.map(symbol => {
      const ticker = tickers[symbol];
      if (!ticker) return ['N/A', 'N/A', 'N/A', 'N/A'];
      
      const price = ticker.last?.toFixed(2) || 'N/A';
      const change = ticker.percentage?.toFixed(2) || '0';
      const changeColor = parseFloat(change) >= 0 ? '{green-fg}' : '{red-fg}';
      
      return [
        symbol.replace('/USDT', ''),
        `$${price}`,
        `${changeColor}${change}%{/}`,
        ticker.quoteVolume ? `$${(ticker.quoteVolume / 1000000).toFixed(1)}M` : 'N/A'
      ];
    });
    
    priceTable.setData({
      headers: ['코인', '가격', '변동', '거래량'],
      data: priceRows
    });
    
    // Change table (sorted)
    const changeRows = symbols
      .map(symbol => {
        const ticker = tickers[symbol];
        return {
          symbol: symbol.replace('/USDT', ''),
          change: ticker?.percentage || 0,
          volume: ticker?.quoteVolume || 0
        };
      })
      .sort((a, b) => b.change - a.change)
      .map(item => {
        const changeColor = item.change >= 0 ? '{green-fg}' : '{red-fg}';
        return [
          item.symbol,
          `${changeColor}${item.change.toFixed(2)}%{/}`,
          `$${(item.volume / 1000000).toFixed(1)}M`
        ];
      });
    
    changeTable.setData({
      headers: ['코인', '24h 변동', '거래량'],
      data: changeRows
    });
    
    // Volume bar chart
    const volumeData = {
      titles: symbols.map(s => s.replace('/USDT', '')),
      data: symbols.map(symbol => {
        const volume = tickers[symbol]?.quoteVolume || 0;
        return Math.round(volume / 1000000); // millions
      })
    };
    
    volumeBar.setData(volumeData);
    
    // Log
    const now = new Date().toLocaleTimeString('ko-KR');
    const topGainer = changeRows[0];
    const topLoser = changeRows[changeRows.length - 1];
    
    log.log(`{cyan-fg}[${now}]{/} 업데이트 #${updateCount}`);
    log.log(`  최고 상승: {green-fg}${topGainer[0]} ${topGainer[1]}{/}`);
    log.log(`  최대 하락: {red-fg}${topLoser[0]} ${topLoser[1]}{/}`);
    
    screen.render();
    
  } catch (error) {
    log.log(`{red-fg}오류: ${error.message}{/}`);
    screen.render();
  }
}

// Initial fetch
log.log('{yellow-fg}🚀 대시보드 시작...{/}');
fetchData();

// Update every 5 seconds
const interval = setInterval(fetchData, 5000);

// Quit
screen.key(['escape', 'q', 'C-c'], () => {
  clearInterval(interval);
  return process.exit(0);
});

screen.render();
