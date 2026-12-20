const main = document.querySelector('main')
const nav = document.querySelector('#nav')
const account = document.querySelector('#account')
const dialog = document.querySelector('dialog')
const editor = document.querySelector('#editor')
const notice = document.querySelector('#notice')
const titles = {orders: 'Заявки', lots: 'Комплекты', criteria: 'Критерии'}
const rub = n => n.toLocaleString('ru-RU') + ' ₽'
const safe = s => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;')
const rows = (items, render) => items.map(render).join('')
let data, active, page = 'orders', selected, timer

function message(text) {
  const error = document.querySelector('dialog[open] .error')
  if (error) {
    error.textContent = text
    return
  }
  notice.textContent = text
  notice.hidden = false
  clearTimeout(timer)
  timer = setTimeout(() => notice.hidden = true, 4000)
}

async function api(path, method = 'GET', body) {
  const response = await fetch('/api/' + path, {
    method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  })
  const value = await response.json()
  if (!response.ok) {
    if (response.status === 401 && path !== 'login') {
      login()
      return null
    }
    throw new Error(typeof value.detail === 'string' ? value.detail : 'Проверьте значения полей')
  }
  return value
}

function login() {
  dialog.close()
  nav.innerHTML = account.innerHTML = ''
  data = selected = null
  page = 'orders'
  main.innerHTML = `<section class="welcome">
    <div class="poster"><small>СППР &nbsp; / &nbsp; Университет</small>
    <h1>Планирование<br>закупок</h1>
    <svg viewBox="0 0 420 198" fill="none" stroke="currentColor" stroke-width="2">
      <g id="cube"><path d="m16 51 77-39 77 39v87l-77 39-77-39zM16 51l77 39 77-39M93 90v87M54 32l77 39v32"/></g>
      <use href="#cube" x="125" y="12" fill="#222f51"/><use href="#cube" x="233" y="-6" fill="#222f51" stroke="#ff9765"/>
    </svg></div>
    <form id="login"><small>Рабочее пространство</small><h2>Вход в систему</h2>
      <label>Логин<input name="login" required autocomplete="username"></label>
      <label>Пароль<input type="password" name="password" required autocomplete="current-password"></label>
      <button class="primary">Войти →</button>
      <p>Демо-доступ<br>Специалист &nbsp; user / user123<br>Администратор &nbsp; admin / admin123</p>
    </form></section>`
}

async function refresh() {
  data = await api('data')
  if (!data) return
  active = data.criteria.filter(c => c.active)
  account.innerHTML = `${data.admin ? 'Администратор' : 'Специалист'} · ${safe(data.login)}
    <button data-action="exit">Выйти</button>`
  render()
}

function render() {
  nav.innerHTML = rows(Object.keys(titles), key =>
    `<button data-page="${key}" class="${key === page ? 'current' : ''}">${titles[key]}</button>`)
  const create = {orders: 'Новая заявка', lots: 'Добавить комплект', criteria: 'Новый критерий'}
  main.innerHTML = `<small>Закупки университета &nbsp; / &nbsp; 0${Object.keys(titles).indexOf(page)+1}</small>
    <div class="line"><h1>${titles[page]} <sup>${data[page].length}</sup></h1>
    ${page === 'orders' || data.admin ? `<button class="primary" data-action="new">＋ ${create[page]}</button>` : ''}</div>
    <section id="content"></section>`
  const content = document.querySelector('#content')
  if (!data[page].length) {
    content.innerHTML = '<p>Здесь пока нет записей.</p>'
    return
  }
  if (page === 'orders') {
    const order = data.orders.find(o => o.id === selected) || data.orders[0]
    selected = order.id
    content.innerHTML = `<div class="workspace"><aside>${rows(data.orders, o =>
      `<button data-order="${o.id}" class="${o.id === selected ? 'chosen' : ''}">
       <small>Заявка № ${o.id}</small><strong>${safe(o.name)}</strong>${rub(o.budget)}</button>`)}</aside>
      <article><div class="line"><h2>${safe(order.name)}</h2>${actions(order.id)}</div>
      <div class="budget"><div>Лимит закупки<strong>${rub(order.budget)}</strong></div>
      <button class="primary" data-action="solve">Рассчитать план →</button></div>
      <div id="result">${goalTable(order)}</div></article></div>`
  } else if (page === 'lots') {
    content.innerHTML = table(['Комплект', 'Цена', ...active.map(c => safe(c.name)), ''],
      data.lots.map(l => [safe(l.name), rub(l.price), ...active.map(c => l.items[c.id] || '–'), data.admin ? actions(l.id) : '']))
  } else {
    content.innerHTML = '<p>Каждый критерий задаёт вид оборудования в штуках. Архивные позиции исключены из расчёта.</p>' +
      table(['Оборудование', 'Статус', ''], data.criteria.map(c =>
        [safe(c.name), c.active ? 'Активен' : 'В архиве', data.admin ? actions(c.id) : '']))
  }
}

function actions(id) {
  return `<div class="actions"><button data-edit="${id}">Изменить</button>
    ${page === 'criteria' ? '' : `<button class="danger" data-delete="${id}">Удалить</button>`}</div>`
}

function table(labels, values) {
  return `<div class="scroll"><table><thead><tr>${rows(labels, s => `<th>${s}</th>`)}</tr></thead>
    <tbody>${rows(values, row => `<tr>${rows(row, v => `<td>${v}</td>`)}</tr>`)}</tbody></table></div>`
}

function goalTable(order, result) {
  const labels = ['Оборудование', 'Приоритет', 'Нужно, шт.']
  if (result) labels.push('В плане', 'Недобор')
  const goals = active.filter(c => order.goals[c.id]?.target)
  return table(labels, goals.map(c => {
    const {target, priority} = order.goals[c.id]
    const row = [safe(c.name), `<b>P${priority}</b>`, target]
    if (result) {
      const n = result.supplied[c.id]
      row.push(n, n < target ? `<em>${target-n}</em>` : '0')
    }
    return row
  }))
}

async function solve() {
  const order = data.orders.find(o => o.id === selected)
  const output = document.querySelector('#result')
  const plan = await api('orders/' + selected + '/calculate', 'POST')
  if (!plan || !output.isConnected) return
  const lots = data.lots.filter(l => plan.lots.includes(l.id))
  output.innerHTML = `<h3>План закупки</h3>
    <div class="summary"><div>К оплате<strong>${rub(plan.cost)}</strong></div>
    <div>Остаток<strong>${rub(order.budget - plan.cost)}</strong></div></div>
    ${lots.length ? table(['Комплект', 'Цена'], lots.map(l => [safe(l.name), rub(l.price)])) :
      '<p>В этом бюджете ни один комплект не сокращает недобор.</p>'}
    <h3>Выполнение целей</h3>${goalTable(order, plan)}
    <h3>Этапы расчёта</h3>
    <p>На каждом этапе сохраняется минимальный недобор предыдущих уровней. При равном результате выбран самый дешёвый план.</p>
    ${table(['Уровень', 'Мин. недобор, шт.', 'Осталось планов'],
      plan.steps.map(s => ['P'+s.priority, s.deficit, s.plans]))}`
}

function edit(id) {
  const obj = data[page].find(o => o.id === id) || {}
  let fields = `<label>Название<input name="name" required maxlength="80" value="${safe(obj.name || '')}"></label>`
  if (page === 'criteria') {
    fields += `<label><input name="active" type="checkbox" ${obj.active === false ? '' : 'checked'}> Активен</label>`
  } else {
    const order = page === 'orders'
    fields += `<label>${order ? 'Бюджет' : 'Цена'}, ₽<input type="number" min="1" max="1000000000000"
      required name="money" value="${obj.budget ?? obj.price ?? ''}"></label>
      <p>${order ? 'P1 — высший приоритет. Ноль исключает цель из расчёта.' : 'Состав одного неделимого комплекта, шт.'}</p>
      ${rows(active, c => `<div class="field"><label for="q${c.id}">${safe(c.name)}</label>
        <input id="q${c.id}" name="q${c.id}" type="number" min="0" max="1000000" required
          value="${obj.items?.[c.id] ?? obj.goals?.[c.id]?.target ?? 0}">
        ${order ? `<select name="p${c.id}" aria-label="Приоритет">
        ${rows([1,2,3,4,5], p => `<option value="${p}" ${obj.goals?.[c.id]?.priority === p ? 'selected' : ''}>P${p}</option>`)}</select>` : ''}
      </div>`)}`
  }
  editor.dataset.id = id || ''
  editor.innerHTML = `<small>${titles[page]}</small><h2>${id ? 'Редактирование' : 'Добавление'}</h2>${fields}
    <div class="error" role="alert"></div><div class="line"><button type="button" data-action="cancel">Отмена</button>
    <button class="primary">Сохранить</button></div>`
  dialog.showModal()
}

document.addEventListener('submit', async event => {
  event.preventDefault()
  const form = event.target
  const values = Object.fromEntries(new FormData(form))
  event.submitter.disabled = true
  try {
    if (form.id === 'login') {
      await api('login', 'POST', values)
    } else {
      const id = editor.dataset.id
      const body = {name: values.name}
      if (page === 'criteria') body.active = !!values.active
      if (page === 'lots') {
        body.price = +values.money
        body.items = Object.fromEntries(active.map(c => [c.id, +values['q'+c.id]]))
      }
      if (page === 'orders') {
        body.budget = +values.money
        body.goals = Object.fromEntries(active.map(c => [c.id, {target: +values['q'+c.id], priority: +values['p'+c.id]}]))
      }
      const result = await api(page + (id ? '/' + id : ''), id ? 'PUT' : 'POST', body)
      if (!data) return
      if (page === 'orders') selected = result
      dialog.close()
    }
    await refresh()
  } catch (e) { message(e.message) }
  finally { event.submitter.disabled = false }
})

document.addEventListener('click', async event => {
  const button = event.target.closest('button')
  if (!button) return
  const d = button.dataset
  try {
    if (d.page) { page = d.page; await refresh() }
    if (d.order) { selected = +d.order; render() }
    if (d.edit || d.action === 'new') edit(+d.edit)
    if (d.action === 'cancel') dialog.close()
    if (d.action === 'exit') { await api('logout', 'POST'); login() }
    if (d.action === 'solve') {
      button.disabled = true
      await solve()
    }
    if (d.delete && confirm('Удалить запись без возможности восстановления?')) {
      await api(page + '/' + d.delete, 'DELETE')
      if (data) await refresh()
    }
  } catch (e) { message(e.message) }
  finally { if (d.action === 'solve') button.disabled = false }
})

refresh().catch(e => message(e.message))
