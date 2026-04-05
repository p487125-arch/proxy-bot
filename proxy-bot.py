import asyncio
import aiohttp
import re
from datetime import datetime

# ===== إعدادات البوت =====
BOT_TOKEN = "8790087941:AAGgXfJRSH8ScF9bh-Bo9-xxdoBFkbR0XvQ"
RAILWAY_TOKEN = "81ba76e0-b927-4b0c-9fc5-56e84e97cfb0"
PROJECT_ID = "cc78c1f8"  # من رابط railway
PROXY_LINK = "tg://proxy?server=junction.proxy.rlwy.net&port=26031&secret=ee000000000000000000000000000000017777772e676f6f676c652e636f6d"

# ===== Railway GraphQL API =====
RAILWAY_API = "https://backboard.railway.app/graphql/v2"

async def railway_request(query, variables=None):
    headers = {
        "Authorization": f"Bearer {RAILWAY_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {"query": query}
    if variables:
        payload["variables"] = variables
    
    async with aiohttp.ClientSession() as session:
        async with session.post(RAILWAY_API, json=payload, headers=headers) as resp:
            return await resp.json()

async def get_deployments():
    query = """
    query {
      projects {
        edges {
          node {
            id
            name
            services {
              edges {
                node {
                  id
                  name
                  deployments(last: 1) {
                    edges {
                      node {
                        id
                        status
                        createdAt
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
    """
    return await railway_request(query)

async def get_logs(deployment_id):
    query = """
    query($deploymentId: String!) {
      deploymentLogs(deploymentId: $deploymentId, tail: 20) {
        timestamp
        message
      }
    }
    """
    return await railway_request(query, {"deploymentId": deployment_id})

# ===== Telegram API =====
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

async def send_message(chat_id, text, parse_mode="HTML"):
    async with aiohttp.ClientSession() as session:
        await session.post(f"{TG_API}/sendMessage", json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode
        })

async def answer_callback(callback_id, text=""):
    async with aiohttp.ClientSession() as session:
        await session.post(f"{TG_API}/answerCallbackQuery", json={
            "callback_query_id": callback_id,
            "text": text
        })

async def send_with_keyboard(chat_id, text, keyboard):
    async with aiohttp.ClientSession() as session:
        await session.post(f"{TG_API}/sendMessage", json={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": {"inline_keyboard": keyboard}
        })

def parse_stats_from_logs(logs):
    connects = 0
    current = 0
    mb = 0.0
    msgs = 0
    
    if not logs:
        return connects, current, mb, msgs
    
    for log in reversed(logs):
        msg = log.get("message", "")
        match = re.search(r'tg:\s*(\d+)\s*connects\s*\((\d+)\s*current\),\s*([\d.]+)\s*MB,\s*(\d+)\s*msgs', msg)
        if match:
            connects = int(match.group(1))
            current = int(match.group(2))
            mb = float(match.group(3))
            msgs = int(match.group(4))
            break
    
    return connects, current, mb, msgs

async def handle_start(chat_id):
    keyboard = [
        [{"text": "📊 الإحصائيات", "callback_data": "stats"},
         {"text": "🔗 رابط البروكسي", "callback_data": "link"}],
        [{"text": "📋 اللوق", "callback_data": "logs"},
         {"text": "🔄 حالة السيرفر", "callback_data": "status"}]
    ]
    text = (
        "👋 <b>مرحبا! أنا بوت إدارة البروكسي</b>\n\n"
        "اختار من القائمة وش تبي تشوف:"
    )
    await send_with_keyboard(chat_id, text, keyboard)

async def handle_stats(chat_id):
    await send_message(chat_id, "⏳ جاري جلب الإحصائيات...")
    
    try:
        data = await get_deployments()
        projects = data.get("data", {}).get("projects", {}).get("edges", [])
        
        deployment_id = None
        for project in projects:
            for service in project["node"]["services"]["edges"]:
                svc_name = service["node"]["name"]
                if "mtprotoproxy" in svc_name:
                    deployments = service["node"]["deployments"]["edges"]
                    if deployments:
                        deployment_id = deployments[0]["node"]["id"]
                        status = deployments[0]["node"]["status"]
                        break
        
        if not deployment_id:
            await send_message(chat_id, "❌ ما قدرت أجد البروكسي")
            return
        
        logs_data = await get_logs(deployment_id)
        logs = logs_data.get("data", {}).get("deploymentLogs", [])
        
        connects, current, mb, msgs = parse_stats_from_logs(logs)
        
        status_emoji = "🟢" if status == "SUCCESS" else "🔴"
        
        text = (
            f"📊 <b>إحصائيات البروكسي</b>\n\n"
            f"{status_emoji} الحالة: <b>{status}</b>\n"
            f"👥 المتصلين الحين: <b>{current}</b>\n"
            f"🔗 إجمالي الاتصالات: <b>{connects}</b>\n"
            f"💬 عدد الرسائل: <b>{msgs}</b>\n"
            f"📦 البيانات المنقولة: <b>{mb} MB</b>\n\n"
            f"🕐 آخر تحديث: {datetime.now().strftime('%H:%M:%S')}"
        )
        
        keyboard = [[{"text": "🔄 تحديث", "callback_data": "stats"}]]
        await send_with_keyboard(chat_id, text, keyboard)
        
    except Exception as e:
        await send_message(chat_id, f"❌ خطأ: {str(e)}")

async def handle_logs(chat_id):
    await send_message(chat_id, "⏳ جاري جلب اللوق...")
    
    try:
        data = await get_deployments()
        projects = data.get("data", {}).get("projects", {}).get("edges", [])
        
        deployment_id = None
        for project in projects:
            for service in project["node"]["services"]["edges"]:
                svc_name = service["node"]["name"]
                if "mtprotoproxy" in svc_name:
                    deployments = service["node"]["deployments"]["edges"]
                    if deployments:
                        deployment_id = deployments[0]["node"]["id"]
                        break
        
        if not deployment_id:
            await send_message(chat_id, "❌ ما قدرت أجد البروكسي")
            return
        
        logs_data = await get_logs(deployment_id)
        logs = logs_data.get("data", {}).get("deploymentLogs", [])
        
        if not logs:
            await send_message(chat_id, "📋 ما في لوق حالياً")
            return
        
        text = "📋 <b>آخر 20 سطر من اللوق:</b>\n\n<code>"
        for log in logs[-10:]:
            msg = log.get("message", "").strip()
            if msg:
                text += f"{msg}\n"
        text += "</code>"
        
        await send_message(chat_id, text)
        
    except Exception as e:
        await send_message(chat_id, f"❌ خطأ: {str(e)}")

async def handle_link(chat_id):
    text = (
        "🔗 <b>رابط البروكسي:</b>\n\n"
        f"<code>{PROXY_LINK}</code>\n\n"
        "📤 شارك هذا الرابط مع أصحابك، يضغطون عليه ويتصلون مباشرة!"
    )
    await send_message(chat_id, text)

async def handle_status(chat_id):
    await send_message(chat_id, "⏳ جاري فحص حالة السيرفر...")
    
    try:
        data = await get_deployments()
        projects = data.get("data", {}).get("projects", {}).get("edges", [])
        
        text = "🖥️ <b>حالة السيرفر:</b>\n\n"
        
        for project in projects:
            proj_name = project["node"]["name"]
            for service in project["node"]["services"]["edges"]:
                svc_name = service["node"]["name"]
                deployments = service["node"]["deployments"]["edges"]
                if deployments:
                    dep = deployments[0]["node"]
                    status = dep["status"]
                    created = dep["createdAt"][:10]
                    
                    emoji = "🟢" if status == "SUCCESS" else "🔴"
                    text += f"{emoji} <b>{svc_name}</b>\n"
                    text += f"   الحالة: {status}\n"
                    text += f"   آخر deploy: {created}\n\n"
        
        keyboard = [[{"text": "🔄 تحديث", "callback_data": "status"}]]
        await send_with_keyboard(chat_id, text, keyboard)
        
    except Exception as e:
        await send_message(chat_id, f"❌ خطأ: {str(e)}")

async def process_update(update):
    if "message" in update:
        chat_id = update["message"]["chat"]["id"]
        text = update["message"].get("text", "")
        
        if text == "/start":
            await handle_start(chat_id)
        elif text == "/stats":
            await handle_stats(chat_id)
        elif text == "/logs":
            await handle_logs(chat_id)
        elif text == "/link":
            await handle_link(chat_id)
        elif text == "/status":
            await handle_status(chat_id)
        else:
            await handle_start(chat_id)
    
    elif "callback_query" in update:
        callback = update["callback_query"]
        chat_id = callback["message"]["chat"]["id"]
        data = callback["data"]
        
        await answer_callback(callback["id"])
        
        if data == "stats":
            await handle_stats(chat_id)
        elif data == "logs":
            await handle_logs(chat_id)
        elif data == "link":
            await handle_link(chat_id)
        elif data == "status":
            await handle_status(chat_id)

async def main():
    print("🤖 البوت شغال...")
    offset = 0
    
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                async with session.get(
                    f"{TG_API}/getUpdates",
                    params={"offset": offset, "timeout": 30}
                ) as resp:
                    data = await resp.json()
                    
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1
                        await process_update(update)
                        
            except Exception as e:
                print(f"خطأ: {e}")
                await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
        
