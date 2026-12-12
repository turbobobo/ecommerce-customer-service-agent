from uuid import uuid4
import os
import requests
import streamlit as st

st.set_page_config(page_title="电商智能客服", page_icon="🛍️")
st.title("电商智能客服")
client = requests.Session()
client.trust_env = False
backend = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")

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
    if api("GET", "/me")["staff"]:
        with st.expander("人工坐席工作台"):
            work = api("GET", "/staff/work")
            for ticket in work["tickets"]:
                st.write(ticket["summary"])
                st.json(ticket.get("messages", ticket["transcript"]))
                if st.button("接单", key="claim_"+ticket["id"]):
                    api("POST", f"/staff/tickets/{ticket['id']}/claim")
                    st.rerun()
                close = st.checkbox("本次回复后关闭工单", key="close_flag_"+ticket["id"])
                response = st.text_area("处理答复", key="reply_"+ticket["id"])
                if st.button("发送人工回复", key="close_"+ticket["id"]):
                    api("POST", f"/staff/tickets/{ticket['id']}/reply", json={"reply":response,"close":close})
                    st.rerun()
            for item in api("GET", "/staff/returns") + work["after_sales"]:
                st.write(item)
                decision = st.selectbox("审核结果", ["approved", "rejected"], key="decision_"+item["id"])
                response = st.text_input("审核说明", key="review_"+item["id"])
                if st.button("提交审核", key="submit_"+item["id"]):
                    api("POST", (f"/staff/returns/{item['id']}/review" if "line_id" in item else f"/staff/after-sales/{item['id']}/review"), json={"decision":decision,"reply":response})
                    st.rerun()
    with st.sidebar:
        st.caption("当前账号：" + st.session_state.get("username", ""))
        if st.button("退出登录"):
            api("POST", "/auth/logout")
            st.session_state.clear()
            st.rerun()
        if st.button("申请售后 / 查看进度", use_container_width=True):
            st.session_state.show_after_sales = True
            st.rerun()
        st.header("历史会话")
        if st.button("＋ 新建会话", use_container_width=True):
            st.session_state.pop("sid", None)
            st.session_state.show_after_sales = False
            st.rerun()
        sessions = api("GET", "/sessions")
        for session in sessions:
            session_id = session["session_id"]
            title_col, delete_col = st.columns([5, 1])
            with title_col:
                if st.button(session["title"], key=session_id, use_container_width=True,
                             type="primary" if session_id == st.session_state.get("sid") else "secondary"):
                    st.session_state.sid = session_id
                    st.session_state.show_after_sales = False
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
                if ticket["status"] == "waiting_user":
                    extra = st.text_area("补充说明", key="extra_"+ticket["id"])
                    if st.button("发送补充", key="extra_send_"+ticket["id"]):
                        api("POST", f"/tickets/{ticket['id']}/message", json={"reply":extra})
                        st.rerun()
                if ticket["status"] == "closed" and st.button("重新打开", key="reopen_"+ticket["id"]):
                    api("POST", f"/tickets/{ticket['id']}/reopen")
                    st.rerun()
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
    if st.session_state.get("show_after_sales"):
        st.subheader("售后申请与进度")
        st.caption("申请提交后由人工审核，当前为演示流程，不执行退款。")
        if st.button("收起售后申请"):
            st.session_state.show_after_sales = False
            st.rerun()
        lines = api("GET", "/order-lines")
        if lines:
            by_id = {line["id"]: line for line in lines}
            line_id = st.selectbox("选择订单商品", list(by_id), format_func=lambda key: f"{key} · {by_id[key]['name']} · 可申请{by_id[key]['available']}件")
            quantity = st.number_input("退货数量", min_value=1, max_value=100, step=1)
            reason = st.text_area("申请原因")
            confirmed = st.checkbox("确认提交给人工审核")
            payload = {"line_id":line_id,"quantity":quantity,"reason":reason,"confirmed":True}
            if st.session_state.get("return_payload") != payload:
                st.session_state.return_payload = payload
                st.session_state.return_key = uuid4().hex
            if st.button("提交售后申请", disabled=not confirmed):
                api("POST", "/returns", json=dict(payload, request_key=st.session_state.return_key))
                st.success("已提交；同一请求重试不会重复创建。驳回后修改原因可重新申请。")
        else:
            st.info("暂无订单明细，请管理员初始化演示明细。")
        st.dataframe(api("GET", "/returns"))
        with st.expander("旧版售后记录"):
            st.dataframe(api("GET", "/after-sales"))
    if question := st.chat_input("请输入问题"):
        intent = any(term in question for term in ("我要退货", "我想退货", "我要退款", "我想退款", "申请退款", "申请退货", "申请售后", "办理售后", "查看售后", "售后进度"))
        if intent and not any(term in question for term in ("不需要", "不想", "不用", "不要")):
            st.session_state.show_after_sales = True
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
