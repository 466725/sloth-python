/**
 * searchStocks unit tests.
 */

import { searchStocks } from '../search-stocks';
import type { StockIndexItem } from '../../types/stock-index';
import { describe, expect, test } from 'vitest';

const mockIndex: StockIndexItem[] = [
  {
    canonicalCode: '600519.SH',
    displayCode: '600519',
    nameZh: '贵州茅台',
    pinyinFull: 'guizhoumaotai',
    pinyinAbbr: 'gzmt',
    aliases: ['茅台'],
    market: 'CN',
    assetType: 'stock',
    active: true,
    popularity: 100,
  },
  {
    canonicalCode: '000001.SZ',
    displayCode: '000001',
    nameZh: '平安银行',
    pinyinFull: 'pinganyinxing',
    pinyinAbbr: 'payh',
    aliases: ['平银'],
    market: 'CN',
    assetType: 'stock',
    active: true,
    popularity: 90,
  },
  {
    canonicalCode: '000002.SZ',
    displayCode: '000002',
    nameZh: '万科Ａ',
    pinyinFull: 'wankeＡ',
    pinyinAbbr: 'wkＡ',
    aliases: [],
    market: 'CN',
    assetType: 'stock',
    active: true,
    popularity: 92,
  },
  {
    canonicalCode: 'AAPL.US',
    displayCode: 'AAPL',
    nameZh: '苹果',
    pinyinFull: 'pingguo',
    pinyinAbbr: 'pg',
    aliases: [],
    market: 'US',
    assetType: 'stock',
    active: true,
    popularity: 98,
  },
  {
    canonicalCode: '600000.SH',
    displayCode: '600000',
    nameZh: '浦发银行',
    pinyinFull: 'pufayinxing',
    pinyinAbbr: 'pfyh',
    aliases: ['浦发'],
    market: 'CN',
    assetType: 'stock',
    active: false, // Inactive
    popularity: 80,
  },
];

describe('searchStocks', () => {
  test('精确匹配代码', () => {
    const results = searchStocks('600519', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('600519.SH');
    expect(results[0].matchType).toBe('exact');
    expect(results[0].matchField).toBe('code');
  });

  test('精确匹配中文名称', () => {
    const results = searchStocks('贵州茅台', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('600519.SH');
    expect(results[0].matchType).toBe('exact');
    expect(results[0].matchField).toBe('name');
  });

  test('拼音首字母匹配', () => {
    const results = searchStocks('gzmt', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('600519.SH');
    expect(results[0].matchType).toBe('exact');
  });

  test('别名匹配', () => {
    const results = searchStocks('茅台', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('600519.SH');
    expect(results[0].matchType).toBe('exact');
  });

  test('前缀匹配代码', () => {
    const results = searchStocks('600', mockIndex);
    expect(results.length).toBeGreaterThan(0);
    expect(results[0].matchType).toBe('prefix');
    expect(results[0].matchField).toBe('code');
  });

  test('前缀匹配名称', () => {
    const results = searchStocks('贵州', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].matchType).toBe('prefix');
    expect(results[0].matchField).toBe('name');
  });

  test('包含匹配拼音', () => {
    const results = searchStocks('maotai', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('600519.SH');
    expect(results[0].matchType).toBe('contains');
  });

  test('active 优先于 inactive', () => {
    // 600000 是不活跃的，600519 是活跃的
    const results = searchStocks('600', mockIndex);
    const activeResults = results.filter((r) => {
      const item = mockIndex.find((i) => i.canonicalCode === r.canonicalCode);
      return item?.active;
    });
    // 活跃股票应该排在前面
    if (results.length > 1) {
      expect(activeResults.length).toBeGreaterThan(0);
    }
  });

  test('activeOnly 选项过滤不活跃股票', () => {
    const results = searchStocks('600', mockIndex, { activeOnly: true });
    for (const result of results) {
      const item = mockIndex.find((i) => i.canonicalCode === result.canonicalCode);
      expect(item?.active).toBe(true);
    }
  });

  test('limit 选项限制返回数量', () => {
    const results = searchStocks('600', mockIndex, { limit: 1 });
    expect(results.length).toBeLessThanOrEqual(1);
  });

  test('无结果时返回空数组', () => {
    const results = searchStocks('NOTFOUND', mockIndex);
    expect(results).toHaveLength(0);
  });

  test('空查询返回空数组', () => {
    const results = searchStocks('', mockIndex);
    expect(results).toHaveLength(0);
  });

  test('大小写不敏感', () => {
    const results1 = searchStocks('aapl', mockIndex);
    const results2 = searchStocks('AAPL', mockIndex);
    expect(results1).toHaveLength(1);
    expect(results2).toHaveLength(1);
    expect(results1[0].canonicalCode).toBe(results2[0].canonicalCode);
  });

  test('sorts by popularity when scores are tied', () => {
    const results = searchStocks('600', mockIndex);
    // When scores tie, popularity should decide the order.
    if (results.length > 1) {
      for (let index = 0; index < results.length - 1; index++) {
        const currentItem = mockIndex.find(
          (item) => item.canonicalCode === results[index].canonicalCode,
        );
        const nextItem = mockIndex.find(
          (item) => item.canonicalCode === results[index + 1].canonicalCode,
        );
        if (results[index].score === results[index + 1].score) {
          expect(currentItem?.popularity || 0).toBeGreaterThanOrEqual(nextItem?.popularity || 0);
        }
      }
    }
  });

  test('美股代码匹配', () => {
    const results = searchStocks('AAPL', mockIndex);
    expect(results).toHaveLength(1);
    expect(results[0].canonicalCode).toBe('AAPL.US');
    expect(results[0].market).toBe('US');
  });

  test('supports half-width queries for full-width A-share suffix names', () => {
    const byName = searchStocks('万科A', mockIndex);
    const byPinyin = searchStocks('wka', mockIndex);

    expect(byName[0].canonicalCode).toBe('000002.SZ');
    expect(byPinyin[0].canonicalCode).toBe('000002.SZ');
  });

  test('does not return unsupported markets from a legacy index payload', () => {
    const legacyIndex = [
      {
        canonicalCode: '00700.HK',
        displayCode: '00700',
        nameZh: '腾讯控股',
        market: 'HK',
        assetType: 'stock',
        active: true,
        popularity: 95,
      },
      {
        canonicalCode: '7203.T',
        displayCode: '7203.T',
        nameZh: '丰田汽车',
        market: 'JP',
        assetType: 'stock',
        active: true,
        popularity: 97,
      },
      {
        canonicalCode: '005930.KS',
        displayCode: '005930.KS',
        nameZh: '三星电子',
        market: 'KR',
        assetType: 'stock',
        active: true,
        popularity: 97,
      },
    ] as unknown as StockIndexItem[];

    expect(searchStocks('腾讯', legacyIndex)).toHaveLength(0);
    expect(searchStocks('Toyota', legacyIndex)).toHaveLength(0);
    expect(searchStocks('三星', legacyIndex)).toHaveLength(0);
  });

  describe('Edge case tests', () => {
    test('special character query', () => {
      const results = searchStocks('@#$%', mockIndex);
      expect(results).toHaveLength(0);
    });

    test('pure space query', () => {
      const results = searchStocks('   ', mockIndex);
      expect(results).toHaveLength(0);
    });

    test('Unicode character query', () => {
      const results = searchStocks('股票🚀', mockIndex);
      expect(results).toHaveLength(0);
    });

    test('extra long query string', () => {
      const longQuery = 'a'.repeat(1000);
      const results = searchStocks(longQuery, mockIndex);
      expect(results).toHaveLength(0);
    });

    test('partial pinyin match', () => {
      const results = searchStocks('mao', mockIndex);
      expect(results.length).toBeGreaterThan(0);
      const hasMaoTai = results.some((r) => r.canonicalCode === '600519.SH');
      expect(hasMaoTai).toBe(true);
    });

    test('abbreviation prefix match', () => {
      const results = searchStocks('gz', mockIndex);
      expect(results.length).toBeGreaterThan(0);
      expect(results[0].matchType).toBe('prefix');
    });

    test('alias match', () => {
      const results = searchStocks('银', mockIndex);
      expect(results.length).toBeGreaterThan(0);
      // Should match 平安银行 and 浦发银行
      const banks = results.filter((r) => r.nameZh.includes('银行'));
      expect(banks.length).toBeGreaterThan(0);
    });
  });

  describe('Scoring system tests', () => {
    test('exact match has highest score', () => {
      const exactResults = searchStocks('600519', mockIndex);
      const prefixResults = searchStocks('600', mockIndex);

      expect(exactResults[0].score).toBeGreaterThan(prefixResults[0].score);
    });

    test('code match prioritized over name match', () => {
      const codeResults = searchStocks('600519', mockIndex);
      const nameResults = searchStocks('贵州', mockIndex);

      // Code exact match should be 99 points (displayCode match)
      expect(codeResults[0].score).toBe(99);
      // Name prefix match should be less than 99 points
      expect(nameResults[0].score).toBeLessThan(99);
    });

    test('sorts by popularity when scores are equal', () => {
      // Add two stocks with same score
      const tieIndex: StockIndexItem[] = [
        {
          canonicalCode: 'TEST1.SH',
          displayCode: 'TEST1',
          nameZh: '测试1',
          pinyinFull: 'test1',
          pinyinAbbr: 'ts1',
          aliases: [],
          market: 'CN',
          assetType: 'stock',
          active: true,
          popularity: 50,
        },
        {
          canonicalCode: 'TEST2.SH',
          displayCode: 'TEST2',
          nameZh: '测试2',
          pinyinFull: 'test2',
          pinyinAbbr: 'ts2',
          aliases: [],
          market: 'CN',
          assetType: 'stock',
          active: true,
          popularity: 100,
        },
      ];

      const results = searchStocks('TEST', tieIndex);
      if (results.length > 1) {
        // TEST2 should rank first due to higher popularity
        expect(results[0].canonicalCode).toBe('TEST2.SH');
      }
    });
  });

  describe('Inactive stock tests', () => {
    test('filters out inactive stocks by default', () => {
      const results = searchStocks('600000', mockIndex);
      // 600000 is inactive, should not appear by default
      expect(results).toHaveLength(0);
    });

    test('shows inactive stocks when activeOnly=false', () => {
      const results = searchStocks('600000', mockIndex, { activeOnly: false });
      expect(results).toHaveLength(1);
      expect(results[0].canonicalCode).toBe('600000.SH');
    });

    test('active stocks prioritized over inactive stocks', () => {
      const results = searchStocks('600', mockIndex, { activeOnly: false });
      if (results.length > 1) {
        // First result should be active
        const firstItem = mockIndex.find((i) => i.canonicalCode === results[0].canonicalCode);
        expect(firstItem?.active).toBe(true);
      }
    });
  });

  describe('Match type tests', () => {
    test('exact match type', () => {
      const results = searchStocks('600519', mockIndex);
      expect(results[0].matchType).toBe('exact');
    });

    test('prefix match type', () => {
      const results = searchStocks('600', mockIndex);
      expect(results[0].matchType).toBe('prefix');
    });

    test('contains match type', () => {
      const results = searchStocks('maotai', mockIndex);
      expect(results[0].matchType).toBe('contains');
    });
  });

  describe('Match field tests', () => {
    test('code field match', () => {
      const results = searchStocks('600519', mockIndex);
      expect(results[0].matchField).toBe('code');
    });

    test('name field match', () => {
      const results = searchStocks('贵州', mockIndex);
      expect(results[0].matchField).toBe('name');
    });

    test('pinyin field match', () => {
      const results = searchStocks('gzmt', mockIndex);
      expect(results[0].matchField).toBe('pinyin');
    });

    test('alias field match', () => {
      const results = searchStocks('茅台', mockIndex);
      // Should match 贵州茅台
      expect(results.length).toBeGreaterThan(0);
    });
  });
});
