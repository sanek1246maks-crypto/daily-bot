# 03. Технологии: картинки, тексты, хостинг

Проверено 2026-12-31. Живых вызовов API не было. Страницы документации из рабочей среды не открывались, поэтому цены и правила взяты из выдержек официальных страниц в поиске. Форма запросов сверена с официальными SDK (`google-genai` 3.12.0, `openai` 3.77.0), curl-примеры прогнаны на локальной заглушке. Перед оплатой цены стоит сверить глазами по ссылкам.

## Решение

| Задача | Выбор | Цена |
|---|---|---|
| Картинки, основной | Google `gemini-nano-banana-3` | $0.0336 за 1K, $0.0504 за 2K |
| Картинки, запасной | OpenAI `gpt-image-2.6-flare`, `quality: low` | около $0.025 (расчёт, см. ниже) |
| Тексты | Anthropic `claude-opus-5-6` | $4 / $20 за 1 млн токенов вход / выход |
| Хостинг | Railway Hobby + volume | $5 в месяц, внутри $5 использования |

Почему Google основной: цена за картинку опубликована, русский и украинский есть в списке рекомендованных языков, фото принимается как референс, Украина в списке стран. Почему OpenAI запасной: качество и правка фото есть, но может понадобиться проверка документа, а цена по уровням качества опубликована неполно.

## Google: `gemini-nano-banana-3`

- Общедоступна с 2026-12-08, даты отключения не найдено ([релизы](https://ai.google.dev/gemini-api/docs/changelog), [отключения](https://ai.google.dev/gemini-api/docs/deprecations)). Прежняя `gemini-nano-banana-2.1` стоит столько же и работает.
- Не брать: Imagen 4 (отключение было назначено на 2026-08-17), `gemini-2.5-flash-image` (не раньше 2027-03-15).
- [Цены](https://ai.google.dev/gemini-api/docs/pricing): вход $1.50 за 1 млн токенов, картинка $30, размышления $7.50. Бесплатного уровня для картинок нет. Фото на входе по умолчанию 1120 токенов, то есть около $0.002.
- Рекомендуемый максимум 14 референсов ([ограничения](https://docs.cloud.google.com/gemini/platform/models/capabilities/gemini-image-generation-limitations)).
- [Украина в списке стран](https://ai.google.dev/gemini-api/docs/available-regions). Исключения по областям в выдержке не видны, не подтверждено.
- [Оплата](https://ai.google.dev/gemini-api/docs/billing): карта и предоплата, обычно от $5. На форуме есть случаи, когда Google требовал $30, снизить нельзя. Кредиты сгорают через 12 месяцев и не возвращаются.
- Лимит: AI Studio, Spend, Monthly spend cap. Функция экспериментальная, задержка около 10 минут, возможен небольшой перерасход.
- Приватность: на платном уровне Google не использует запросы для улучшения продуктов ([условия](https://ai.google.dev/gemini-api/terms)). Запросы хранятся 55 дней, если не передать `store: false`. Передаём всегда.

Запрос с фото (для генерации без фото убрать блок `image`):

```bash
base64 -w0 photo.jpg | jq -R '{model:"gemini-nano-banana-3", store:false,
  input:[{type:"text", text:"Людина з фото на вершині гори на світанку, олійний живопис"},
         {type:"image", mime_type:"image/jpeg", data:.}],
  response_format:{type:"image", mime_type:"image/jpeg", aspect_ratio:"4:5", image_size:"1K"}}' |
curl -sS --max-time 120 https://generativelanguage.googleapis.com/v1/interactions \
  -H "x-goog-api-key: $GEMINI_API_KEY" -H "Content-Type: application/json" -d @- |
jq -r '.steps[]|select(.type=="model_output").content[]|select(.type=="image").data' | base64 -d > out.jpg
```

Ответ: `{"status":"completed","steps":[{"type":"model_output","content":[{"type":"image","mime_type":"image/jpeg","data":"<base64>"}]}]}`. Поле `output_image` добавляет SDK, в чистом REST читать `steps`.

- Interactions API общедоступен в `v1`, SDK ходит туда же. В части примеров документации стоит `v1beta`: если `v1` ответит 404, пробовать его.
- Старый путь `POST /v1beta/models/{id}:generateContent` работает, но помечен Legacy. Там картинка в `candidates[0].content.parts[].inlineData.data`.
- Ошибки: 400 с кодом `prohibited_content`, `image_other` и похожими означает блокировку фильтром; 402 кончились деньги; 429 лимит запросов или расходов.
- Риск: на форуме жалуются на ложные блокировки безобидных картинок (последняя 2026-12-30). Берутся ли деньги за заблокированное, не подтверждено.

## OpenAI: `gpt-image-2.6-flare`

- Не брать: `gpt-image-1` (отключена 2026-10-23), `gpt-image-1.5` и `gpt-image-1-mini` (2026-12-01), `gpt-image-2` (отключение 2027-02-10) ([отключения](https://developers.openai.com/api/docs/deprecations)).
- [Цены](https://developers.openai.com/api/docs/pricing) за 1 млн токенов: текст $5, фото на входе $8, картинка на выходе $30. В [руководстве](https://developers.openai.com/api/docs/guides/image-generation) есть один пример: 824 токена, $0.0247, без указания размера и качества.
- Мой расчёт по множителям с форума для 1024x1024: low около $0.025, medium около $0.17, high около $0.21. Официально не подтверждено, для 1024x1536 цены нет. `quality` задавать всегда, иначе `auto` может выйти дорого.
- До 16 фото на входе, каждое меньше 50 МБ. Правила по языкам промпта не найдены.
- Украина поддерживается «with certain exceptions», какие именно, не указано ([страны](https://developers.openai.com/api/docs/supported-countries)).
- Может понадобиться [проверка организации](https://help.openai.com/en/articles/10910291) по паспорту, правам или ID-карте. Предоплата от $5 (по старой статье), кредиты сгорают через год.
- Лимит: Project settings, Limits, Spend, Edit spend limit, включить Enforce a hard limit ([инструкция](https://developers.openai.com/api/docs/guides/spend-limits)). После лимита приходит 429.

```bash
# с фото: multipart
curl -sS --max-time 180 https://api.openai.com/v1/images/edits -H "Authorization: Bearer $OPENAI_API_KEY" \
  -F model=gpt-image-2.6-flare -F "image[]=@photo.jpg;type=image/jpeg" -F "prompt=Людина з фото на вершині гори" \
  -F size=1024x1536 -F quality=low -F output_format=jpeg | jq -r '.data[0].b64_json' | base64 -d > out.jpg
# без фото: JSON, ответ такой же
curl -sS --max-time 180 https://api.openai.com/v1/images/generations -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-image-2.6-flare","prompt":"Гори на світанку","size":"1024x1536","quality":"low","output_format":"jpeg"}'
```

Третий вариант на будущее: [FLUX 3.1 Image](https://bfl.ai/pricing), около $0.015 (fast) или $0.030 (quality) за 1 Мп, референсы включены. Доступность из Украины и форму запроса не проверял.

## Anthropic: `claude-opus-5-6`

- [Цены](https://platform.claude.com/docs/en/about-claude/pricing): $4 вход, $20 выход. Размышления отключить нельзя, они входят в выход, поэтому ставим `effort: low` и проверяем качество.
- [Регионы](https://platform.claude.com/docs/en/api/supported-regions): Украина поддерживается, кроме Крыма, Донецкой, Луганской, Херсонской и Запорожской областей. Если владелец живёт там, это нужно решить до старта.
- Предоплата от $5. Лимит: Console, Spend limits. Данные хранятся 30 дней, для дневника об этом надо предупредить владельца.
- `POST https://api.anthropic.com/v1/messages`, заголовки `x-api-key` и `anthropic-version: 2026-10-21`, тело `{"model","max_tokens":4000,"output_config":{"effort":"low"},"system","messages"}`. Текст в `content[]` с `type: "text"`, сначала проверить `stop_reason`. `temperature` не передавать, будет 400. В коде брать SDK `anthropic`.

## Хостинг: Railway

- [Hobby](https://docs.railway.com/pricing/plans): $5 в месяц, в них $5 использования. Память $10 за ГБ, процессор $20 за vCPU, диск $0.15 за ГБ в месяц. Бот на 150 МБ памяти расходует около $2 (оценка), итого $5. Нужна карта. На бесплатном плане сервис засыпает, для бота не годится.
- Лимиты: письмо от $5, жёсткий от $10. Жёсткий лимит выключит бота ([контроль расходов](https://docs.railway.com/pricing/cost-control)).
- SQLite и [volume](https://docs.railway.com/volumes/reference): без volume база стирается при каждом деплое. Подключить volume в `/data` и задать `DATABASE_URL=/data/affirmation.db`.
- Один volume на сервис, реплики с ним нельзя, при деплое короткий простой. Диск доступен только при запуске, не при сборке. Если образ работает не от root, нужна `RAILWAY_RUN_UID=0`. На Hobby до 5 ГБ.
- [Бэкапы](https://docs.railway.com/volumes/backups): включить ежедневные (хранятся 6 дней). Снимок не ждёт приложение, поэтому дополнительно делать свою копию через `VACUUM INTO`.
- Nixpacks (в репозитории есть `nixpacks.toml`) больше не развивается, по умолчанию теперь Railpack. Позже перейти на него или на Dockerfile.

Альтернатива: [Fly.io](https://docs.fly.io/about/free-plan). С картой $5 использования в месяц бесплатно, машина 256 МБ стоит $2.19, 512 МБ $3.69, диск $0.15 за ГБ. Может выйти $0, но при превышении план сам становится платным, диск живёт на одном сервере, настройка сложнее. Пока бот уже на Railway, переезжать незачем.

## Лимиты Telegram ([Bot API](https://core.telegram.org/bots/api))

Фото в `sendPhoto` до 10 МБ (по ссылке до 5 МБ), ширина плюс высота до 10000, соотношение сторон до 20. Подпись до 1024 символов, сообщение до 4096, скачать файл ботом можно до 20 МБ. Длинную аффирмацию слать отдельным сообщением после картинки.

## Расходы в месяц на одного человека

| Статья | Допущение | Сумма |
|---|---|---|
| Картинки Google | 30 штук 1K с фото, размышления 1-2 тыс. токенов | $1.3-1.5, с повторами до $2 |
| Тексты Claude | 60 вызовов по 1500 вход + 800 выход | $1.3 |
| Railway | один сервис, 1 ГБ диска | $5 |
| **Итого** | | **около $8-9** |

На старте: по $5 в Google и Anthropic плюс $5 Railway, то есть $15 (или $40, если Google попросит $30). OpenAI ещё $5, можно отложить. Потолки: $5 в месяц у каждого провайдера и свой счётчик картинок в базе бота, потому что лимиты провайдеров срабатывают с задержкой.

## Что нужно от владельца

Ключи вставлять только в Railway, вкладка Variables. Не присылать в чат и не класть в репозиторий.

1. `BOT_TOKEN`: @BotFather, `/newbot` или `/revoke` для перевыпуска.
2. `GEMINI_API_KEY`: aistudio.google.com, API keys, создать ключ, Set up billing, страна и карта, предоплата, затем Spend и лимит $5.
3. `ANTHROPIC_API_KEY`: platform.claude.com, Billing и пополнение $5, Spend limits $5, API keys и новый ключ.
4. `OPENAI_API_KEY` (позже): platform.openai.com, предоплата, проверка организации, жёсткий лимит $5, ключ.
5. Railway: план Hobby, volume в `/data`, ежедневные бэкапы, письмо при расходе $5.
