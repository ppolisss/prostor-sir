// Необязательная проверка интерфейса. Запуск из корня проекта: node tests/browser.cjs
const assert = require('node:assert/strict');
const { spawn, spawnSync } = require('node:child_process');
const { once } = require('node:events');
const { mkdtemp, rm, rmdir } = require('node:fs/promises');
const { createServer } = require('node:net');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');

function playwright() {
  try {
    return require('playwright');
  } catch (error) {
    if (error.code !== 'MODULE_NOT_FOUND') throw error;
    // В некоторых установках Playwright поставляется вместе с Node.
    return require(require('node:module').createRequire(process.execPath).resolve('playwright'));
  }
}

const { chromium } = playwright();
const host = '127.0.0.1';

async function freePort() {
  for (let port = 8100; port <= 8199; port++) {
    const probe = createServer();
    try {
      probe.listen(port, host);
      await once(probe, 'listening');
      await new Promise(resolve => probe.close(resolve));
      return port;
    } catch (error) {
      if (!['EADDRINUSE', 'EACCES'].includes(error.code)) throw error;
    }
  }
  throw Error('Нет свободного порта в диапазоне 8100–8199.');
}

async function scenario(page, url) {
  page.setDefaultTimeout(10000);
  const errors = [];
  page.on('pageerror', err => errors.push(err.message));
  page.on('response', r => {
    if (r.status() >= 400) errors.push(r.status() + ' ' + r.url());
  });
  const click = name => page.getByRole('button', { name, exact: true }).click();
  const tab = name => page.getByRole('link', { name, exact: true }).click();
  const dialog = page.getByRole('dialog');
  const text = value => page.getByText(value, { exact: true }).waitFor();
  const hall = 'Лекторий «Своды»';
  await page.goto(url);
  assert.ok(await page.locator('link[rel=stylesheet]').first().evaluate(link => link.sheet?.cssRules.length),
    'Стили страницы не загрузились');
  await page.locator('#results .card').first().waitFor();
  assert.equal(await page.locator('#dataset').inputValue(), 'demo');
  await click('Пример семинара');
  const winners = dialog.locator('#example .winner td:first-child');
  await winners.first().waitFor();
  assert.deepEqual(await winners.allTextContents(), ['Зал А']);
  await click('Важнее метро');
  assert.deepEqual(await winners.allTextContents(), ['Зал Б']);
  await click('Равные веса');
  assert.deepEqual(await winners.allTextContents(), ['Зал А', 'Зал Б']);
  await dialog.getByText('Матрицы SIR').click();
  assert.equal(await dialog.locator('.matrices table:visible').count(), 3);
  await click('Закрыть');
  // Понедельник, четыре часа. Не зависим от того, в какой день запущен тест.
  await page.locator('#request [name=date]').fill('2030-01-14');
  await click('Подобрать');
  await page.locator('#results .card').filter({ hasText: hall }).getByText(/12\s400/).waitFor();
  await click('Сохранить расчёт');
  await click('Зарегистрироваться');
  await dialog.getByLabel('Имя').fill('Мария');
  await dialog.getByLabel('Электронная почта').fill('organizer@example.org');
  await dialog.getByLabel('Пароль').fill('Test-browser-123');
  await click('Создать аккаунт');
  await text('Расчёт сохранён в истории');
  await tab('История');
  await text('Актуально');

  await tab('Каталог');
  await click('Изменить · ' + hall);
  const rate = dialog.locator('[name=rate]');
  assert.equal(await rate.inputValue(), '3100');
  await rate.fill('3900');
  await click('Сохранить изменения');
  await dialog.waitFor({ state: 'hidden' });
  await tab('История');
  await text('Нужен пересчёт');
  await click('Открыть');
  await click('Сравнить версии');
  const diff = dialog.getByRole('table').filter({ hasText: 'Сейчас' });
  const row = diff.getByRole('row').filter({ hasText: hall });
  await row.waitFor();
  const cells = await row.getByRole('cell').allTextContents();
  assert.equal(cells[2].replace(/\D/g, ''), '12400', 'Исходная цена должна сохраниться');
  assert.equal(cells[5].replace(/\D/g, ''), '15600', 'Новый тариф должен попасть в сравнение');
  await click('Закрыть');
  await click('Удалить расчёт');
  await click('Удалить');
  await text('Здесь пока нет расчётов');
  await click('Мария');
  await dialog.getByText(/Администратор/).waitFor();
  await click('Выйти');
  await text('Войдите в профиль');
  await page.reload();
  await text('Войдите в профиль');
  assert.deepEqual(errors, []);
}

async function main() {
  const port = await freePort();
  const url = 'http://' + host + ':' + port;
  const dir = await mkdtemp(join(tmpdir(), 'zal-browser-'));
  const database = join(dir, 'test.sqlite3');
  let server, closed, browser, startupError;
  const interrupt = () => {
    startupError = Error('Тест прерван.');
    browser?.close().catch(() => {});
  };
  process.on('SIGINT', interrupt);
  process.on('SIGTERM', interrupt);
  try {
    server = spawn('python', ['-m', 'zal', '--port', String(port), '--database', database], {
      cwd: resolve(__dirname, '..'), windowsHide: true, shell: false, stdio: 'inherit',
      env: { ...process.env, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' },
    });
    server.once('error', error => { startupError = error; });
    closed = new Promise(resolve => server.once('close', resolve));
    for (let i = 0; ; i++) {
      if (startupError) throw startupError;
      if (server.exitCode !== null || i >= 100) throw Error('Сервер не запустился.');
      const response = await fetch(url + '/api/bootstrap', { signal: AbortSignal.timeout(1000) })
        .catch(() => null);
      if (response) {
        assert.equal((await response.json()).first_run, true, 'Ожидалась чистая база данных');
        break;
      }
      await delay(100);
    }
    browser = await chromium.launch({ handleSIGINT: false, handleSIGTERM: false });
    if (startupError) throw startupError;
    const page = await browser.newPage({ locale: 'ru-RU', viewport: { width: 1440, height: 980 } });
    await scenario(page, url);
  } finally {
    try {
      await browser?.close();
    } finally {
      if (server?.pid && server.exitCode === null && server.signalCode === null) {
        // На Windows интерпретатор из .venv может запустить дочерний python.exe.
        if (process.platform !== 'win32' ||
            spawnSync('taskkill.exe', ['/PID', String(server.pid), '/T', '/F'],
              { windowsHide: true, stdio: 'ignore' }).status !== 0) {
          server.kill();
        }
      }
      await closed;
      for (const suffix of ['', '-wal', '-shm', '-journal']) {
        await rm(database + suffix, { force: true });
      }
      await rmdir(dir);
      process.off('SIGINT', interrupt);
      process.off('SIGTERM', interrupt);
    }
  }
  console.log('OK. Регистрация, сохранение, смена тарифа, сравнение версий, удаление и выход.');
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
