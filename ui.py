import requests
import streamlit as st

st.set_page_config(page_title="电商智能客服", page_icon="🛍️")
st.title("电商智能客服")
client = requests.Session()
client.trust_env = False
backend = "http://127.0.0.1:8000"

def api(method, path, **kwargs):
    headers = {"Authorization": "Bearer " + st.session_state.get("token", "")}
    response = client.request(method, backend + path, headers=headers, timeout=240, **kwargs)
    if not response.ok:
        if response.status_code == 401:
            st.session_state.pop("token", None)
        raise RuntimeError(str(response.json().get("detail", "服务请求失败")))
    return response.json()

if not st.session_state.get("token"):
    st.info("请先登录。注册后会生成账号专属演示订单。")
    with st.form("login"):
        mode = st.radio("操作", ["登录", "注册"], horizontal=True)
        username = st.text_input("用户名（3～40位字母、数字或下划线）")
        password = st.text_input("密码（至少8位）", type="password")
        submitted = st.form_submit_button("确认")
    if submitted:
        try:
            result = api("POST", "/auth/login" if mode == "登录" else "/auth/register",
                         json={"username": username, "password": password})
            st.session_state.clear()
            st.session_state.token = result["token"]
            st.session_state.username = result["username"]
            st.rerun()
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            st.error(str(exc) if isinstance(exc, RuntimeError) else "无法连接后端")
    st.stop()

try:
    with st.sidebar:
        st.caption("当前账号：" + st.session_state.get("username", ""))
        if st.button("退出登录"):
            api("POST", "/auth/logout")
            st.session_state.clear()
            st.rerun()
        st.header("历史会话")
        if st.button("＋ 新建会话", use_container_width=True):
            st.session_state.pop("sid", None)
            st.rerun()
        sessions = api("GET", "/sessions")
        for session in sessions:
            session_id = session["session_id"]
            title_col, delete_col = st.columns([5, 1])
            with title_col:
                if st.button(session["title"], key=session_id, use_container_width=True,
                             type="primary" if session_id == st.session_state.get("sid") else "secondary"):
                    st.session_state.sid = session_id
                    st.rerun()
            with delete_col:
                if st.button("🗑", key=f"delete_{session_id}", help="删除会话"):
                    st.session_state.pending_delete = session_id
                    st.rerun()
            if st.session_state.get("pending_delete") == session_id:
                st.warning("确认删除此会话？聊天记录和关联工单将一并删除，无法撤销。")
                confirm_col, cancel_col = st.columns(2)
                with confirm_col:
                    if st.button("确认删除", key=f"confirm_{session_id}"):
                        api("DELETE", f"/sessions/{session_id}")
                        if st.session_state.get("sid") == session_id:
                            st.session_state.pop("sid", None)
                        st.session_state.pop(f"older_{session_id}", None)
                        st.session_state.pop("pending_delete", None)
                        st.rerun()
                with cancel_col:
                    if st.button("取消", key=f"cancel_{session_id}"):
                        st.session_state.pop("pending_delete", None)
                        st.rerun()
        with st.expander("我的演示订单"):
            for order in api("GET", "/orders"):
                st.write(order["id"], order["status"])
        st.divider()
        st.subheader("人工工单")
        st.caption("仅保存本地待处理工单，尚未接通外部人工平台。")
        summary = st.text_area("问题说明", max_chars=1000)
        if st.button("提交工单并暂停机器人", disabled=not st.session_state.get("sid")):
            if not summary.strip():
                st.warning("请填写问题说明")
            else:
                result = api("POST", f"/sessions/{st.session_state.sid}/tickets", json={"summary": summary})
                st.success("工单编号：" + result["ticket_id"])
        with st.expander("我的工单"):
            for ticket in api("GET", "/tickets"):
                st.write(ticket["id"], ticket["status"], ticket["summary"])
    sid = st.session_state.get("sid")
    if not sid:
        st.info("请输入问题开始咨询，发送后会自动保存会话。")
    # 前端逐页加载历史；接口每页最多100条。
    records = api("GET", f"/sessions/{sid}/messages") if sid else []
    if len(records) == 100:
        if st.button("加载更早记录"):
            st.session_state[f"older_{sid}"] = True
        if st.session_state.get(f"older_{sid}"):
            page = records
            while len(page) == 100:
                page = api("GET", f"/sessions/{sid}/messages", params={"before": page[0]["id"]})
                records = page + records
    for message in records:
        with st.chat_message(message["role"]):
            st.write(message["content"])
            if message["sources"]:
                with st.expander("知识库参考"):
                    st.json(message["sources"])
    if question := st.chat_input("请输入问题"):
        with st.chat_message("user"):
            st.write(question)
        with st.spinner("正在处理…"):
            if not sid:
                sid = api("POST", "/sessions")["session_id"]
                st.session_state.sid = sid
            api("POST", "/chat", json={"session_id": sid, "message": question})
        st.rerun()
except (requests.RequestException, RuntimeError, ValueError) as exc:
    st.error(str(exc) if isinstance(exc, RuntimeError) else "无法连接后端，请确认服务已启动")
    if st.button("重新加载"):
        st.rerun()
