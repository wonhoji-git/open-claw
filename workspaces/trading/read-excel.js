import XLSX from 'xlsx';

const filePath = '/Users/astravision/Desktop/project/fect-api-portal/src/main/resources/templates/excel/module/lq/document/portal/invoice/FECT_Invoice.xlsx';

try {
  const workbook = XLSX.readFile(filePath);
  
  console.log('📄 파일명:', filePath.split('/').pop());
  console.log('📊 시트 목록:', workbook.SheetNames.join(', '));
  console.log('\n');
  
  // 각 시트 내용 미리보기
  workbook.SheetNames.forEach((sheetName, idx) => {
    console.log(`\n🔹 시트 ${idx + 1}: ${sheetName}`);
    console.log('─'.repeat(60));
    
    const sheet = workbook.Sheets[sheetName];
    const data = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: '' });
    
    // 전체 행 표시 (빈 행 제외)
    data.forEach((row, rowIdx) => {
      // 빈 행이 아닌 경우만 표시
      const hasContent = row.some(cell => cell !== '' && cell !== null && cell !== undefined);
      
      if (hasContent) {
        const rowStr = row.map(cell => {
          const str = String(cell);
          return str.length > 25 ? str.substring(0, 22) + '...' : str;
        }).filter(s => s.trim()).join(' | ');
        
        if (rowStr.trim()) {
          console.log(`행${rowIdx + 1}: ${rowStr}`);
        }
      }
    });
    
    console.log(`\n총 ${data.length}행 (데이터 있는 행: ${data.filter(r => r.some(c => c)).length}개)`);
  });
  
} catch (error) {
  console.error('오류:', error.message);
}
