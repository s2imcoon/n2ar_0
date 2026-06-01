'use strict';

const path = require('path');
const fs = require('fs');

describe('CLI 환경 검증', () => {
  test('package.json에 bin 항목이 있다', () => {
    const pkg = require('../../package.json');
    expect(pkg.bin).toBeDefined();
    expect(pkg.bin['claude-code-templates']).toBe('src/index.js');
  });

  test('컴포넌트 유형 디렉토리가 모두 존재한다', () => {
    const types = ['agents', 'commands', 'mcps', 'settings', 'hooks', 'templates'];
    for (const type of types) {
      const dir = path.join(__dirname, '..', '..', 'cli-tool', 'components', type);
      expect(fs.existsSync(dir)).toBe(true);
    }
  });

  test('generate_components_json.py 스크립트가 존재한다', () => {
    const scriptPath = path.join(__dirname, '..', '..', 'scripts', 'generate_components_json.py');
    expect(fs.existsSync(scriptPath)).toBe(true);
  });

  test('.env.example이 존재한다', () => {
    const envPath = path.join(__dirname, '..', '..', '.env.example');
    expect(fs.existsSync(envPath)).toBe(true);
  });

  test('.gitignore가 .env를 포함한다', () => {
    const gitignorePath = path.join(__dirname, '..', '..', '.gitignore');
    const content = fs.readFileSync(gitignorePath, 'utf-8');
    expect(content).toContain('.env');
    expect(content).not.toContain('.env.example');
  });
});
