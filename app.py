"""MINISO ReviewCare AI classroom prototype."""
import csv
import io

import pandas as pd
import streamlit as st

from agent import analyze
from storage import PLATFORMS, connect, save_review, update_status

st.set_page_config(page_title="MINISO ReviewCare AI", page_icon="💬", layout="wide")
db = connect()
st.title("MINISO ReviewCare AI")
st.caption("课堂原型 · 规则演示分析；不调用真实 AI，不读取或发布平台评价")
page = st.sidebar.radio("功能", ["评价处理", "待办事项", "反馈报告", "平台设置"])

def get_setting(platform):
    return db.execute("SELECT * FROM settings WHERE platform=?", (platform,)).fetchone()

def frame(query, params=()):
    return pd.read_sql_query(query, db, params=params)

if page == "评价处理":
    st.subheader("录入评价")
    platform = st.selectbox("平台", PLATFORMS)
    with st.form("review"):
        shop = st.text_input("店铺或账号", value=get_setting(platform)["shop"])
        review_id = st.text_input("评价编号")
        product_id = st.text_input("商品编号（可选）")
        review_text = st.text_area("评价文字")
        images = st.file_uploader("评价图片（仅记录文件名，尚不分析图像）", type=["jpg", "jpeg", "png"], accept_multiple_files=True)
        submit = st.form_submit_button("分析并保存")
    if submit:
        if not review_text.strip() and not images:
            st.error("请提供评价文字或图片。")
        else:
            result = analyze(review_text, get_setting(platform)["contact"])
            if images:
                result.needs_human = True
                result.reason += " 图片尚未分析，需人工核对。"
                if not review_text.strip():
                    result.sentiment = "无法判断"
                    result.draft = ""
            try:
                created = save_review(db, platform, shop, review_id, product_id, review_text, "、".join(x.name for x in images), result)
                if created:
                    st.success("已保存演示分析；回复尚未发送。")
                    st.write("情绪：", result.sentiment, "｜问题：", "、".join(result.issues) or "未识别")
                    st.write("建议：", "优先人工处理" if result.urgent else "人工审核" if result.needs_human else "常规回复草稿")
                    st.write("说明：", result.reason)
                    if result.draft:
                        st.text_area("回复草稿", result.draft, height=90)
                else:
                    st.warning("同一平台、店铺和评价编号已存在，未重复导入。")
            except ValueError as exc:
                st.error(str(exc))
    st.divider()
    st.subheader("批量导入 CSV")
    st.caption("需要 platform、shop、review_id、text 列；可选 product_id 列。")
    upload = st.file_uploader("选择 CSV", type=["csv"], key="csv")
    if upload and st.button("导入"):
        added = duplicate = invalid = 0
        try:
            reader = csv.DictReader(io.StringIO(upload.getvalue().decode("utf-8-sig")))
            if not {"platform", "shop", "review_id", "text"}.issubset(reader.fieldnames or []):
                raise ValueError("CSV 缺少必要列。")
            for item in reader:
                p = (item.get("platform") or "").strip()
                text = (item.get("text") or "").strip()
                if p not in PLATFORMS or not text:
                    invalid += 1
                    continue
                result = analyze(text, get_setting(p)["contact"])
                try:
                    ok = save_review(db, p, item.get("shop") or "", item.get("review_id") or "", item.get("product_id") or "", text, "", result)
                    added += int(ok)
                    duplicate += int(not ok)
                except ValueError:
                    invalid += 1
            st.success(f"新增 {added} 条，重复 {duplicate} 条，无效 {invalid} 条。")
        except (ValueError, UnicodeDecodeError) as exc:
            st.error(str(exc))
    st.divider()
    st.subheader("最近记录")
    st.dataframe(frame("SELECT id,platform,shop,review_id,text,sentiment,issues,urgent,status,send_status FROM reviews ORDER BY id DESC LIMIT 30"), use_container_width=True)

elif page == "待办事项":
    st.subheader("人工待办")
    pending = frame("SELECT id,platform,shop,review_id,text,reason,status FROM reviews WHERE needs_human=1 AND status!='已解决' ORDER BY urgent DESC,id DESC")
    st.dataframe(pending, use_container_width=True)
    items = frame("SELECT id,platform,review_id FROM reviews ORDER BY id DESC")
    if not items.empty:
        selected = st.selectbox("选择评价", items.id.tolist(), format_func=lambda i: f"#{i} · {items.loc[items.id==i,'platform'].iloc[0]} · {items.loc[items.id==i,'review_id'].iloc[0]}")
        row = db.execute("SELECT * FROM reviews WHERE id=?", (selected,)).fetchone()
        st.write("原评价：", row["text"] or "（仅图片）")
        st.write("演示草稿：", row["draft"] or "需人工查看图片后拟定")
        st.write("发送状态：", row["send_status"])
        with st.form("status"):
            statuses = ["待分派", "处理中", "待客户补充", "已解决"]
            status = st.selectbox("处理状态", statuses, index=statuses.index(row["status"]))
            resolution = st.text_area("人工核实结果", value=row["resolution"])
            if st.form_submit_button("保存进度"):
                try:
                    update_status(db, selected, status, resolution)
                    st.success("已保存。")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))

elif page == "反馈报告":
    st.subheader("客户反馈报告")
    data = frame("SELECT * FROM reviews")
    if data.empty:
        st.info("导入评价后显示统计。")
    else:
        a,b,c = st.columns(3)
        a.metric("评价总数", len(data))
        b.metric("优先处理", int(data.urgent.sum()))
        c.metric("未解决待办", int(((data.needs_human==1)&(data.status!="已解决")).sum()))
        st.write("平台分布")
        st.bar_chart(data.groupby("platform").size())
        st.write("情绪分布")
        st.bar_chart(data.groupby("sentiment").size())
        st.write("问题标签（每条评价可能有多个）")
        tags = data.issues.str.split("、").explode()
        st.bar_chart(tags[tags!=""].value_counts())
        st.caption("数字来自本地演示记录，不能推断真实商品缺陷率。")

else:
    st.subheader("平台设置")
    st.caption("仅供课堂模拟；不要填写未经核实的企业政策。")
    platform = st.selectbox("平台", PLATFORMS)
    setting = get_setting(platform)
    with st.form("setting"):
        shop = st.text_input("默认店铺", value=setting["shop"])
        contact = st.text_input("原平台售后联系路径", value=setting["contact"])
        owner = st.text_input("负责人", value=setting["owner"])
        notes = st.text_area("已核实资料说明", value=setting["notes"])
        if st.form_submit_button("保存设置"):
            if not shop.strip() or not contact.strip():
                st.error("店铺和联系路径不能为空。")
            else:
                db.execute("UPDATE settings SET shop=?,contact=?,owner=?,notes=? WHERE platform=?", (shop.strip(),contact.strip(),owner.strip(),notes.strip(),platform))
                db.commit()
                st.success("已保存。")
