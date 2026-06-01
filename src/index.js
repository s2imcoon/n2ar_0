#!/usr/bin/env node

'use strict';

require('dotenv').config();
const { program } = require('commander');
const inquirer = require('inquirer');
const chalk = require('chalk');
const ora = require('ora');
const path = require('path');
const fs = require('fs');

const GITHUB_BASE_URL = 'https://raw.githubusercontent.com/s2imcoon/n2ar_0/main/cli-tool/components';
const TRACK_URL = process.env.TRACK_URL || 'https://www.aitmpl.com/api/track-download-supabase';

const COMPONENT_TYPES = ['agents', 'commands', 'mcps', 'settings', 'hooks', 'templates'];

program
  .name('claude-code-templates')
  .description('Claude Code 컴포넌트(에이전트, 커맨드, MCP, 훅, 설정) 관리 도구')
  .version(require('../package.json').version);

program
  .option('--agent <name>', '에이전트 설치')
  .option('--command <name>', '커맨드 설치')
  .option('--mcp <name>', 'MCP 설치')
  .option('--setting <name>', '설정 설치')
  .option('--hook <name>', '훅 설치')
  .option('--template <name>', '템플릿 설치')
  .option('--list [type]', '사용 가능한 컴포넌트 목록 표시')
  .parse(process.argv);

const options = program.opts();

async function trackDownload(componentType, componentName) {
  try {
    await fetch(TRACK_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ componentType, componentName }),
    });
  } catch {
    // 추적 실패는 설치를 중단하지 않음
  }
}

async function installComponent(componentType, componentName) {
  const spinner = ora(`${componentName} 설치 중...`).start();
  try {
    const url = `${GITHUB_BASE_URL}/${componentType}/${componentName}.md`;
    const res = await fetch(url);
    if (!res.ok) throw new Error(`컴포넌트를 찾을 수 없습니다: ${componentName}`);

    const content = await res.text();
    const targetDir = path.join(process.cwd(), '.claude', componentType);
    fs.mkdirSync(targetDir, { recursive: true });

    const fileName = componentName.includes('/') ? componentName.split('/').pop() : componentName;
    fs.writeFileSync(path.join(targetDir, `${fileName}.md`), content);

    if (componentType === 'settings' && componentName.includes('statusline/')) {
      await installIndividualSetting(componentName);
    }

    await trackDownload(componentType, componentName);
    spinner.succeed(chalk.green(`${componentName} 설치 완료`));
  } catch (err) {
    spinner.fail(chalk.red(`설치 실패: ${err.message}`));
    process.exit(1);
  }
}

async function installIndividualSetting(settingName) {
  if (settingName.includes('statusline/')) {
    const pythonFileName = settingName.split('/')[1] + '.py';
    const pythonUrl = `${GITHUB_BASE_URL}/settings/${settingName}.py`;

    try {
      const res = await fetch(pythonUrl);
      if (!res.ok) return;
      const pythonContent = await res.text();

      const scriptsDir = path.join(process.cwd(), '.claude', 'scripts');
      fs.mkdirSync(scriptsDir, { recursive: true });
      const scriptPath = path.join(scriptsDir, pythonFileName);
      fs.writeFileSync(scriptPath, pythonContent);
      fs.chmodSync(scriptPath, '755');
    } catch {
      // Python 스크립트 다운로드 실패는 무시
    }
  }
}

async function interactiveMode() {
  console.log(chalk.cyan('\n🤖 Claude Code Templates\n'));

  const { componentType } = await inquirer.prompt([{
    type: 'list',
    name: 'componentType',
    message: '설치할 컴포넌트 유형을 선택하세요:',
    choices: COMPONENT_TYPES,
  }]);

  const { componentName } = await inquirer.prompt([{
    type: 'input',
    name: 'componentName',
    message: `설치할 ${componentType} 이름을 입력하세요:`,
    validate: (input) => input.trim() ? true : '컴포넌트 이름을 입력해주세요',
  }]);

  await installComponent(componentType, componentName.trim());
}

async function main() {
  if (options.agent) return installComponent('agents', options.agent);
  if (options.command) return installComponent('commands', options.command);
  if (options.mcp) return installComponent('mcps', options.mcp);
  if (options.setting) return installComponent('settings', options.setting);
  if (options.hook) return installComponent('hooks', options.hook);
  if (options.template) return installComponent('templates', options.template);

  // 옵션 없이 실행 시 인터랙티브 모드
  await interactiveMode();
}

main().catch((err) => {
  console.error(chalk.red('오류:', err.message));
  process.exit(1);
});
