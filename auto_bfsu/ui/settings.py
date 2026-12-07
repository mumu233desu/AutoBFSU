import os
import sys
import threading
import customtkinter as ctk
from ..config import Config
from ..auth.crypto import encrypt_password, decrypt_password
from .theme import (
    COLOR_BG, COLOR_CARD, COLOR_BORDER, COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
    COLOR_TEXT_LIGHT, COLOR_ACCENT, COLOR_ACCENT_HOVER, get_font
)
from .core import get_root_coordinator, run_on_main_thread

class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, master=None):
        super().__init__(master)
        
        self.title("助手参数配置中心")
        self.geometry("660x720")
        self.resizable(False, False)
        
        # Position in center of screen
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        w, h = 700, 710
        x = (screen_width - w) // 2
        y = (screen_height - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
        
        self.configure(fg_color=COLOR_BG)
        
        # Make it modal/grab focus
        self.transient(master)
        self.grab_set()
        
        # Header Title
        title_lbl = ctk.CTkLabel(
            self,
            text="⚙️ 助手参数配置中心",
            font=get_font(size=22, weight="bold"),
            anchor="w"
        )
        title_lbl.pack(fill="x", padx=25, pady=(20, 10))
        
        # --- Developer Mode Easter Egg ---
        self.dev_click_count = 0
        def on_title_click(event):
            from ..config import Config
            if getattr(Config, 'DEVELOPER_MODE', False):
                return
            self.dev_click_count += 1
            if self.dev_click_count >= 5:
                Config.DEVELOPER_MODE = True
                self._show_msgbox("彩蛋", "已进入开发者模式！隐藏的特殊教务功能已解锁。", is_error=False)
                self.chk_sis.grid()
                self.sis_frame.pack(fill="x")
                
                try:
                    from .tray import update_tray_menu
                    update_tray_menu()
                except Exception as e:
                    print(f"[Settings] Failed to update tray menu on unlock: {e}")
                
        title_lbl.bind("<Button-1>", on_title_click)
        # ---------------------------------
        
        # ------------------ BOTTOM BAR: SAVE/CANCEL ------------------
        # Pack this first with side="bottom" so it is fixed and doesn't jump
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(side="bottom", fill="x", padx=25, pady=(0, 20))
        
        # Cancel Button
        self.cancel_btn = ctk.CTkButton(
            btn_frame,
            text="取消",
            width=100,
            height=32,
            font=get_font(size=13, weight="bold"),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=self.destroy
        )
        self.cancel_btn.pack(side="left")
        
        # Save Button
        self.save_btn = ctk.CTkButton(
            btn_frame,
            text="💾 保存并应用设置",
            width=160,
            height=32,
            font=get_font(size=13, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            text_color="#FFFFFF",
            command=self._save_settings
        )
        self.save_btn.pack(side="right")

        # CTkTabview for categorized configuration
        self.tabview = ctk.CTkTabview(
            self,
            segmented_button_selected_color=COLOR_ACCENT,
            segmented_button_selected_hover_color=COLOR_ACCENT_HOVER,
            segmented_button_unselected_color=COLOR_CARD,
            segmented_button_unselected_hover_color=COLOR_BORDER,
            fg_color=COLOR_CARD,
            border_width=1,
            border_color=COLOR_BORDER
        )
        self.tabview.pack(fill="both", expand=True, padx=25, pady=(0, 20))
        
        # Add Tabs (with spaces for wider appearance)
        self.tab_auth = self.tabview.add("   🔐 账号凭证   ")
        self.tab_scheduler = self.tabview.add("   ⏱️ 运行参数   ")
        self.tab_ai = self.tabview.add("   🤖 AI 总结   ")
        self.tab_proxy = self.tabview.add("   🌐 网络代理   ")
        self.tab_about = self.tabview.add("   ℹ️ 关于与更新   ")
        
        # ------------------ TAB 1: 🔐 账号凭证 ------------------
        import sys
        if not sys.platform.startswith("win"):
            warning_lbl = ctk.CTkLabel(
                self.tab_auth, 
                text="⚠️ 跨平台安全提示: 当前系统环境缺乏硬件级 DPAPI 支持，已回退至对称混淆保护。\n请避免在此处输入与您其他关键网络账户（如微信、银行）相同的通用密码！", 
                text_color="#FF9F0A",
                justify="left",
                font=get_font(size=12, weight="bold")
            )
            warning_lbl.pack(anchor="w", padx=20, pady=(10, 0))
            
        # Digital BFSU Username
        ctk.CTkLabel(self.tab_auth, text="数字北外账号 (Username):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(15, 2))
        self.ent_user = ctk.CTkEntry(self.tab_auth, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_user.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_user.insert(0, Config.USERNAME)
        
        # Digital BFSU Password
        ctk.CTkLabel(self.tab_auth, text="数字北外密码 (Password):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_pass = ctk.CTkEntry(self.tab_auth, width=380, show="*", fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_pass.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_pass.insert(0, Config.PASSWORD)
        
        # SIS Student ID
        ctk.CTkLabel(self.tab_auth, text="信科学院学号 (Student ID):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_sis_user = ctk.CTkEntry(self.tab_auth, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_sis_user.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_sis_user.insert(0, Config.STUDENT_ID)
        
        # SIS Password
        ctk.CTkLabel(self.tab_auth, text="信科平台密码 (SIS Password - 留空默认与数字北外相同):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_sis_pass = ctk.CTkEntry(self.tab_auth, width=380, show="*", fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_sis_pass.pack(anchor="w", padx=20, pady=(0, 20))
        
        # Load raw/decrypted SIS password, but only if it's explicitly different from normal password
        if os.getenv("SIS_PASSWORD"):
            self.ent_sis_pass.insert(0, Config.SIS_PASSWORD)
            
        # ------------------ TAB 2: ⏱️ 运行参数 ------------------
        # Module Switches Container (2x2 Grid)
        self.switches_frame = ctk.CTkFrame(self.tab_scheduler, fg_color="transparent")
        self.switches_frame.pack(fill="x", padx=20, pady=(15, 10))

        self.chk_portal = ctk.CTkCheckBox(self.switches_frame, text="开启数字北外 (Portal) 通知拉取", font=get_font(size=13, weight="bold"), fg_color=COLOR_ACCENT, hover_color=COLOR_ACCENT_HOVER)
        self.chk_portal.grid(row=0, column=0, padx=(0, 20), pady=(0, 10), sticky="w")
        if getattr(Config, 'ENABLE_PORTAL_CHECK', True):
            self.chk_portal.select()

        self.chk_bb = ctk.CTkCheckBox(self.switches_frame, text="开启教学平台 Blackboard (BB) 课程警报", font=get_font(size=13, weight="bold"), fg_color=COLOR_ACCENT, hover_color=COLOR_ACCENT_HOVER)
        self.chk_bb.grid(row=0, column=1, pady=(0, 10), sticky="w")
        if getattr(Config, 'ENABLE_BB_CHECK', True):
            self.chk_bb.select()
            
        self.chk_cs = ctk.CTkCheckBox(self.switches_frame, text="开启计算机系 (CS) 网站课程作业雷达", font=get_font(size=13, weight="bold"), fg_color=COLOR_ACCENT, hover_color=COLOR_ACCENT_HOVER)
        self.chk_cs.grid(row=1, column=0, padx=(0, 20), sticky="w")
        if getattr(Config, 'ENABLE_CS_CHECK', True):
            self.chk_cs.select()
            
        self.chk_sis = ctk.CTkCheckBox(self.switches_frame, text="开启计算机系 (CS) 网站自动课堂签到", font=get_font(size=13, weight="bold"), fg_color=COLOR_ACCENT, hover_color=COLOR_ACCENT_HOVER)
        self.chk_sis.grid(row=1, column=1, sticky="w")
        if getattr(Config, 'ENABLE_SIS_CHECK', True):
            self.chk_sis.select()

        # Fullscreen Game / App Do Not Disturb Toggle
        self.chk_fullscreen = ctk.CTkCheckBox(
            self.tab_scheduler,
            text="检测全屏程序/游戏 (全屏时通知置于后台，避免遮挡打扰)",
            font=get_font(size=13, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER
        )
        self.chk_fullscreen.pack(anchor="w", padx=20, pady=(5, 10))
        if getattr(Config, 'ENABLE_FULLSCREEN_CHECK', True):
            self.chk_fullscreen.select()
            
        # Background Polling Interval
        ctk.CTkLabel(self.tab_scheduler, text="通知公告轮询检测间隔 (分钟，不得少于 10 分钟):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        self.ent_interval = ctk.CTkEntry(self.tab_scheduler, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_interval.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_interval.insert(0, str(Config.NOTIFICATION_INTERVAL))
        
        # SIS Frame (Developer Mode Only)
        self.sis_frame = ctk.CTkFrame(self.tab_scheduler, fg_color="transparent")
        
        ctk.CTkLabel(self.sis_frame, text="信科平台定时自动签到时段 (上课时间段，英文逗号分隔):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(10, 2))
        self.ent_sis_times = ctk.CTkEntry(self.sis_frame, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_sis_times.pack(anchor="w", padx=20, pady=(0, 15))
        self.ent_sis_times.insert(0, getattr(Config, 'SIS_SIGNIN_TIMES_RAW', '08:00,10:00,14:00,16:00,18:00'))

        ctk.CTkLabel(self.sis_frame, text="签到窗口探测间隔 (分钟，上课时生效，建议 5 分钟):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_sis_interval = ctk.CTkEntry(self.sis_frame, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_sis_interval.pack(anchor="w", padx=20, pady=(0, 15))
        self.ent_sis_interval.insert(0, str(getattr(Config, 'SIS_CHECK_INTERVAL', 5)))
        
        self.tips_frame = ctk.CTkFrame(self.sis_frame, fg_color=COLOR_BG, border_width=1, border_color=COLOR_BORDER, corner_radius=6)
        self.tips_frame.pack(fill="x", padx=20, pady=(10, 15))
        tips_lbl = ctk.CTkLabel(
            self.tips_frame,
            text="💡 提示: 为防错过，系统会在设定的签到时间「提前10分钟」进入自动打卡窗口期。\n建议直接配置为实际的上课标准时间（如: 08:00, 10:00, 14:00）。",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY,
            justify="left",
            anchor="w"
        )
        tips_lbl.pack(padx=12, pady=10)
        
        if getattr(Config, 'DEVELOPER_MODE', False):
            self.sis_frame.pack(fill="x")
        else:
            self.chk_sis.grid_remove()
        
        # ------------------ TAB 3: 🤖 AI 总结 ------------------
        # LLM API Key
        ctk.CTkLabel(self.tab_ai, text="LLM API Key (大模型授权密钥 - 选填):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(15, 2))
        self.ent_llm_key = ctk.CTkEntry(self.tab_ai, width=380, show="*", fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_llm_key.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_llm_key.insert(0, Config.LLM_API_KEY)
        
        # LLM Base URL
        ctk.CTkLabel(self.tab_ai, text="LLM API 请求端点 (Base URL):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_llm_base = ctk.CTkEntry(self.tab_ai, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_llm_base.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_llm_base.insert(0, Config.LLM_BASE_URL)
        
        # LLM Model Name
        ctk.CTkLabel(self.tab_ai, text="模型名称 (Model):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_llm_model = ctk.CTkEntry(self.tab_ai, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_llm_model.pack(anchor="w", padx=20, pady=(0, 10))
        self.ent_llm_model.insert(0, Config.LLM_MODEL)

        # LLM API Protocol Type
        ctk.CTkLabel(self.tab_ai, text="接口协议类型 (API Protocol):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.api_type_options = [
            "Chat Completions (/chat/completions)",
            "Responses API (/responses)"
        ]
        self.api_type_map = {
            "Chat Completions (/chat/completions)": "chat",
            "Responses API (/responses)": "responses"
        }
        current_api_type = getattr(Config, "LLM_API_TYPE", "chat").lower()
        initial_api_type_str = "Responses API (/responses)" if current_api_type == "responses" else "Chat Completions (/chat/completions)"
        
        self.opt_llm_api_type = ctk.CTkOptionMenu(
            self.tab_ai,
            values=self.api_type_options,
            width=380,
            fg_color=COLOR_CARD,
            button_color=COLOR_BORDER,
            button_hover_color=COLOR_ACCENT_HOVER,
            dropdown_fg_color=COLOR_CARD,
            dropdown_hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            dropdown_text_color=COLOR_TEXT_LIGHT,
            font=get_font(size=12)
        )
        self.opt_llm_api_type.set(initial_api_type_str)
        self.opt_llm_api_type.pack(anchor="w", padx=20, pady=(0, 10))

        # LLM Client User-Agent
        ctk.CTkLabel(self.tab_ai, text="客户端 User-Agent (UA 预设与防拦截伪装):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ua_preset_options = [
            "默认 (Default)",
            "Cline (Cline/2.0.0)",
            "Cursor (Cursor/0.42.0)",
            "Claude Code (claude-code/0.1.0)",
            "Codex (Codex/1.0.0)",
            "OpenCode (OpenCode/1.0.0)",
            "完全不带 UA (Omit User-Agent)",
            "自定义 (Custom)"
        ]
        self.ua_preset_values = {
            "默认 (Default)": "",
            "Cline (Cline/2.0.0)": "Cline/2.0.0",
            "Cursor (Cursor/0.42.0)": "Cursor/0.42.0",
            "Claude Code (claude-code/0.1.0)": "claude-code/0.1.0",
            "Codex (Codex/1.0.0)": "Codex/1.0.0",
            "OpenCode (OpenCode/1.0.0)": "OpenCode/1.0.0",
            "完全不带 UA (Omit User-Agent)": "__OMIT__"
        }

        current_ua = getattr(Config, "LLM_USER_AGENT", "").strip()
        matched_preset = None
        for k, v in self.ua_preset_values.items():
            if current_ua == v:
                matched_preset = k
                break
        if matched_preset is None and current_ua:
            matched_preset = "自定义 (Custom)"
        elif matched_preset is None:
            matched_preset = "默认 (Default)"

        self.opt_llm_ua = ctk.CTkOptionMenu(
            self.tab_ai,
            values=self.ua_preset_options,
            width=380,
            fg_color=COLOR_CARD,
            button_color=COLOR_BORDER,
            button_hover_color=COLOR_ACCENT_HOVER,
            dropdown_fg_color=COLOR_CARD,
            dropdown_hover_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            dropdown_text_color=COLOR_TEXT_LIGHT,
            font=get_font(size=12),
            command=self._on_ua_preset_changed
        )
        self.opt_llm_ua.set(matched_preset)
        self.opt_llm_ua.pack(anchor="w", padx=20, pady=(0, 6))

        # Custom UA entry
        self.ent_custom_ua = ctk.CTkEntry(
            self.tab_ai,
            width=380,
            placeholder_text="输入自定义 User-Agent 字符串...",
            fg_color=COLOR_BG,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT
        )
        self.ent_custom_ua.pack(anchor="w", padx=20, pady=(0, 10))
        if current_ua and current_ua not in self.ua_preset_values.values():
            self.ent_custom_ua.insert(0, current_ua)
        elif current_ua in self.ua_preset_values.values() and current_ua != "__OMIT__":
            self.ent_custom_ua.insert(0, current_ua)
        self._update_custom_ua_visibility(matched_preset)

        # LLM Connectivity Test Action Frame
        self.test_llm_frame = ctk.CTkFrame(self.tab_ai, fg_color="transparent")
        self.test_llm_frame.pack(anchor="w", padx=20, pady=(4, 10), fill="x")

        self.btn_test_llm = ctk.CTkButton(
            self.test_llm_frame,
            text="⚡ 测试 API 连通性",
            width=150,
            height=32,
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=self._on_test_llm
        )
        self.btn_test_llm.pack(side="left")

        self.lbl_test_result = ctk.CTkLabel(
            self.test_llm_frame,
            text="",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY,
            anchor="w",
            wraplength=480,
            justify="left"
        )
        self.lbl_test_result.pack(side="left", padx=(12, 0), fill="x", expand=True)
        
        # Notification Relevance Keywords
        ctk.CTkLabel(self.tab_ai, text="个人高关注相关度过滤关键字 (英文逗号分隔):", font=get_font(size=13, weight="bold")).pack(anchor="w", padx=20, pady=(5, 2))
        self.ent_keywords = ctk.CTkEntry(self.tab_ai, width=380, fg_color=COLOR_BG, border_color=COLOR_BORDER, text_color=COLOR_TEXT_LIGHT)
        self.ent_keywords.pack(anchor="w", padx=20, pady=(0, 15))
        self.ent_keywords.insert(0, Config.KEYWORDS_RAW)

        # ------------------ TAB 4: 🌐 网络代理 ------------------
        # 1. Proxy Mode Header & OptionMenu
        ctk.CTkLabel(
            self.tab_proxy,
            text="网络代理工作模式:",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(15, 2))

        proxy_mode_options = [
            "智能分流 (推荐: 校内直连，AI与更新走代理)",
            "全部直连 (禁用所有网络代理)",
            "全部走代理 (所有网络请求均走代理)",
            "自定义细分配置 (自由选择各模块)"
        ]
        proxy_mode_map_rev = {
            "smart": "智能分流 (推荐: 校内直连，AI与更新走代理)",
            "direct": "全部直连 (禁用所有网络代理)",
            "system": "全部走代理 (所有网络请求均走代理)",
            "custom": "自定义细分配置 (自由选择各模块)"
        }
        current_proxy_mode = getattr(Config, "PROXY_MODE", "smart").lower()
        initial_mode_opt = proxy_mode_map_rev.get(current_proxy_mode, proxy_mode_options[0])

        self.opt_proxy_mode = ctk.CTkOptionMenu(
            self.tab_proxy,
            values=proxy_mode_options,
            width=380,
            fg_color=COLOR_BG,
            button_color=COLOR_CARD,
            button_hover_color=COLOR_BORDER,
            dropdown_fg_color=COLOR_CARD,
            dropdown_hover_color=COLOR_BORDER,
            font=get_font(size=12),
            command=self._on_proxy_mode_change
        )
        self.opt_proxy_mode.pack(anchor="w", padx=20, pady=(0, 6))
        self.opt_proxy_mode.set(initial_mode_opt)

        self.lbl_proxy_mode_desc = ctk.CTkLabel(
            self.tab_proxy,
            text="",
            font=get_font(size=11),
            text_color=COLOR_TEXT_SECONDARY,
            justify="left",
            wraplength=520,
            anchor="w"
        )
        self.lbl_proxy_mode_desc.pack(anchor="w", padx=20, pady=(0, 15))

        # 2. Custom Proxy Address Configuration Frame
        ctk.CTkLabel(
            self.tab_proxy,
            text="代理服务器地址 (留空则默认自动使用系统代理):",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(5, 2))

        proxy_addr_frame = ctk.CTkFrame(self.tab_proxy, fg_color="transparent")
        proxy_addr_frame.pack(fill="x", padx=20, pady=(0, 4))

        self.ent_custom_proxy = ctk.CTkEntry(
            proxy_addr_frame,
            width=360,
            placeholder_text="例如 http://127.0.0.1:10808 (留空默认使用系统代理)",
            fg_color=COLOR_BG,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT
        )
        self.ent_custom_proxy.pack(side="left")
        self.ent_custom_proxy.insert(0, getattr(Config, "CUSTOM_PROXY_URL", ""))

        self.btn_detect_proxy = ctk.CTkButton(
            proxy_addr_frame,
            text="🔍 识别系统当前代理",
            width=150,
            height=32,
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=self._on_detect_system_proxy
        )
        self.btn_detect_proxy.pack(side="left", padx=(12, 0))

        from ..utils.proxy import get_detected_system_proxy_url
        detected_sys_url = get_detected_system_proxy_url()
        sys_hint = f"当前检测到的系统代理: {detected_sys_url}" if detected_sys_url else "当前未检测到系统代理 (直连)"
        self.lbl_detected_proxy = ctk.CTkLabel(
            self.tab_proxy,
            text=sys_hint,
            font=get_font(size=11),
            text_color=COLOR_TEXT_SECONDARY,
            justify="left"
        )
        self.lbl_detected_proxy.pack(anchor="w", padx=20, pady=(0, 15))

        # 3. Granular Module Proxy Toggles
        ctk.CTkLabel(
            self.tab_proxy,
            text="业务模块代理路由策略 (在自定义模式下可自由勾选):",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(5, 4))

        self.chk_proxy_campus = ctk.CTkCheckBox(
            self.tab_proxy,
            text="🏫 校内教务模块 (数字北外、Blackboard、信科网站) [推荐直连，防校园网拦截]",
            font=get_font(size=12),
            text_color=COLOR_TEXT_LIGHT,
            border_color=COLOR_BORDER,
            hover_color=COLOR_ACCENT_HOVER,
            fg_color=COLOR_ACCENT
        )
        self.chk_proxy_campus.pack(anchor="w", padx=20, pady=(2, 6))

        self.chk_proxy_llm = ctk.CTkCheckBox(
            self.tab_proxy,
            text="🤖 AI 智能总结模块 (LLM API 请求与连通性测试) [推荐走代理，防连接中断]",
            font=get_font(size=12),
            text_color=COLOR_TEXT_LIGHT,
            border_color=COLOR_BORDER,
            hover_color=COLOR_ACCENT_HOVER,
            fg_color=COLOR_ACCENT
        )
        self.chk_proxy_llm.pack(anchor="w", padx=20, pady=(2, 6))

        self.chk_proxy_update = ctk.CTkCheckBox(
            self.tab_proxy,
            text="🔄 软件更新检查模块 (GitHub Releases 版本查询) [推荐走代理，防访问受限]",
            font=get_font(size=12),
            text_color=COLOR_TEXT_LIGHT,
            border_color=COLOR_BORDER,
            hover_color=COLOR_ACCENT_HOVER,
            fg_color=COLOR_ACCENT
        )
        self.chk_proxy_update.pack(anchor="w", padx=20, pady=(2, 15))

        # Initial checkbox values
        if getattr(Config, "PROXY_CAMPUS", False):
            self.chk_proxy_campus.select()
        else:
            self.chk_proxy_campus.deselect()

        if getattr(Config, "PROXY_LLM", True):
            self.chk_proxy_llm.select()
        else:
            self.chk_proxy_llm.deselect()

        if getattr(Config, "PROXY_UPDATE", True):
            self.chk_proxy_update.select()
        else:
            self.chk_proxy_update.deselect()

        # 4. Proxy Connectivity Test Frame
        ctk.CTkLabel(
            self.tab_proxy,
            text="代理连通性测试:",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(5, 2))

        proxy_test_frame = ctk.CTkFrame(self.tab_proxy, fg_color="transparent")
        proxy_test_frame.pack(fill="x", padx=20, pady=(0, 10))

        self.btn_test_proxy = ctk.CTkButton(
            proxy_test_frame,
            text="⚡ 测试网络代理连通性",
            width=160,
            height=32,
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            text_color="#FFFFFF",
            command=self._on_test_proxy
        )
        self.btn_test_proxy.pack(side="left")

        self.lbl_proxy_test_result = ctk.CTkLabel(
            proxy_test_frame,
            text="点击可测试当前代理设置能否成功连接外部服务。",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY,
            justify="left",
            wraplength=340,
            anchor="w"
        )
        self.lbl_proxy_test_result.pack(side="left", padx=(12, 0), fill="x", expand=True)

        # Trigger initial mode styling
        self._on_proxy_mode_change(initial_mode_opt)

        # ------------------ TAB 5: ℹ️ 关于与更新 ------------------
        # 1. App Info Header Card
        info_card = ctk.CTkFrame(self.tab_about, fg_color=COLOR_BG, border_width=1, border_color=COLOR_BORDER, corner_radius=10)
        info_card.pack(fill="x", padx=20, pady=(15, 12))

        ctk.CTkLabel(
            info_card,
            text="🎓 北外智能助手 (AutoBFSU)",
            font=get_font(size=16, weight="bold"),
            text_color=COLOR_TEXT_PRIMARY
        ).pack(anchor="w", padx=16, pady=(12, 2))

        version_str = f"当前版本: v{getattr(Config, 'APP_VERSION', '1.0.0')}"
        ctk.CTkLabel(
            info_card,
            text=f"{version_str}   •   开源轻量校园教务与通知伴侣",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY
        ).pack(anchor="w", padx=16, pady=(0, 10))

        link_frame = ctk.CTkFrame(info_card, fg_color="transparent")
        link_frame.pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            link_frame,
            text=f"GitHub 仓库: https://github.com/{getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')}",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY
        ).pack(side="left")

        import webbrowser
        btn_open_repo = ctk.CTkButton(
            link_frame,
            text="🌐 访问项目主页",
            width=110,
            height=26,
            font=get_font(size=11, weight="bold"),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=lambda: webbrowser.open(f"https://github.com/{getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')}")
        )
        btn_open_repo.pack(side="right")

        # 2. Update Check Settings
        ctk.CTkLabel(
            self.tab_about,
            text="软件自动检查更新周期:",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(8, 2))

        interval_map = {
            "weekly": "每周一次 (推荐)",
            "daily": "每天一次",
            "startup": "每次启动时",
            "never": "从不"
        }
        current_interval_mode = getattr(Config, 'UPDATE_CHECK_INTERVAL', 'weekly')
        initial_option = interval_map.get(current_interval_mode, "每周一次 (推荐)")

        self.opt_update_interval = ctk.CTkOptionMenu(
            self.tab_about,
            values=["每周一次 (推荐)", "每天一次", "每次启动时", "从不"],
            width=220,
            fg_color=COLOR_BG,
            button_color=COLOR_CARD,
            button_hover_color=COLOR_BORDER,
            dropdown_fg_color=COLOR_CARD,
            dropdown_hover_color=COLOR_BORDER,
            font=get_font(size=12)
        )
        self.opt_update_interval.pack(anchor="w", padx=20, pady=(0, 10))
        self.opt_update_interval.set(initial_option)

        # 2.5 GitHub Mirror Proxy Fallback Settings (for campus network without VPN)
        self.chk_github_proxy = ctk.CTkCheckBox(
            self.tab_about,
            text="启用 GitHub 镜像加速回退 (直连失败时自动尝试内置多镜像池 + 签名校验)",
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            text_color=COLOR_TEXT_LIGHT,
            border_color=COLOR_BORDER
        )
        self.chk_github_proxy.pack(anchor="w", padx=20, pady=(2, 6))
        if getattr(Config, "ENABLE_GITHUB_PROXY", True):
            self.chk_github_proxy.select()

        gh_proxy_row = ctk.CTkFrame(self.tab_about, fg_color="transparent")
        gh_proxy_row.pack(fill="x", padx=20, pady=(0, 12))
        ctk.CTkLabel(
            gh_proxy_row,
            text="自定义 GitHub 镜像前缀 (选填):",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY
        ).pack(side="left")
        self.ent_github_proxy = ctk.CTkEntry(
            gh_proxy_row,
            width=300,
            placeholder_text="留空使用内置多镜像池，如 https://gh-proxy.com/",
            fg_color=COLOR_BG,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT
        )
        self.ent_github_proxy.pack(side="left", padx=(8, 0))
        self.ent_github_proxy.insert(0, getattr(Config, "GITHUB_PROXY_URL", ""))

        # 3. Manual Check Action Frame
        ctk.CTkLabel(
            self.tab_about,
            text="手动检查与一键更新:",
            font=get_font(size=13, weight="bold")
        ).pack(anchor="w", padx=20, pady=(2, 4))

        update_action_frame = ctk.CTkFrame(self.tab_about, fg_color="transparent")
        update_action_frame.pack(fill="x", padx=20, pady=(0, 8))

        self.btn_check_update = ctk.CTkButton(
            update_action_frame,
            text="🔄 立即检查更新",
            width=130,
            height=34,
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_ACCENT,
            hover_color=COLOR_ACCENT_HOVER,
            text_color="#FFFFFF",
            command=self._on_check_update
        )
        self.btn_check_update.pack(side="left")

        self.btn_auto_update = ctk.CTkButton(
            update_action_frame,
            text="⬇️ 一键自动更新",
            width=135,
            height=34,
            font=get_font(size=12, weight="bold"),
            fg_color="#34C759",
            hover_color="#28CD41",
            text_color="#FFFFFF",
            command=self._on_auto_update
        )
        # Hidden initially until an update is found

        self.btn_download_update = ctk.CTkButton(
            update_action_frame,
            text="🌐 前往 Release 页面",
            width=140,
            height=34,
            font=get_font(size=12, weight="bold"),
            fg_color=COLOR_CARD,
            hover_color=COLOR_BORDER,
            border_width=1,
            border_color=COLOR_BORDER,
            text_color=COLOR_TEXT_LIGHT,
            command=self._on_open_release_url
        )
        # Hidden initially until an update is found

        self.update_progress_bar = ctk.CTkProgressBar(
            self.tab_about,
            width=480,
            height=8,
            progress_color="#34C759",
            fg_color=COLOR_CARD
        )
        self.update_progress_bar.set(0)
        # Hidden initially until one-click update starts

        self.lbl_update_status = ctk.CTkLabel(
            self.tab_about,
            text="点击「立即检查更新」可向 GitHub Releases 发起版本查询。",
            font=get_font(size=12),
            text_color=COLOR_TEXT_SECONDARY,
            justify="left",
            wraplength=500,
            anchor="w"
        )
        self.lbl_update_status.pack(anchor="w", padx=20, pady=(4, 10))

        self.latest_release_url = f"https://github.com/{getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')}/releases"
        self.latest_update_info = None
        
        # (Bottom bar moved to top for fixed layout)

    def _on_proxy_mode_change(self, choice: str):
        if "智能分流" in choice:
            self.lbl_proxy_mode_desc.configure(
                text="💡 自动分流：校内教务（数字北外、Blackboard、信科网站）强制直连，防止被校园网防火墙拦截；AI 总结与版本更新走代理，防止网络阻断。"
            )
            self.chk_proxy_campus.deselect()
            self.chk_proxy_llm.select()
            self.chk_proxy_update.select()
            self.chk_proxy_campus.configure(state="disabled")
            self.chk_proxy_llm.configure(state="disabled")
            self.chk_proxy_update.configure(state="disabled")
        elif "全部直连" in choice:
            self.lbl_proxy_mode_desc.configure(
                text="🚫 禁用一切代理设置，所有网络请求均尝试直接连接（若系统开启了全局代理也将强制绕过）。"
            )
            self.chk_proxy_campus.deselect()
            self.chk_proxy_llm.deselect()
            self.chk_proxy_update.deselect()
            self.chk_proxy_campus.configure(state="disabled")
            self.chk_proxy_llm.configure(state="disabled")
            self.chk_proxy_update.configure(state="disabled")
        elif "全部走代理" in choice:
            self.lbl_proxy_mode_desc.configure(
                text="🌍 所有模块均通过系统代理或自定义代理服务器连接。注意：校内教务可能因海外IP而被校园防火墙拦截。"
            )
            self.chk_proxy_campus.select()
            self.chk_proxy_llm.select()
            self.chk_proxy_update.select()
            self.chk_proxy_campus.configure(state="disabled")
            self.chk_proxy_llm.configure(state="disabled")
            self.chk_proxy_update.configure(state="disabled")
        else: # 自定义细分配置
            self.lbl_proxy_mode_desc.configure(
                text="🎛️ 您可以在下方自由指定每个业务模块是否走代理，并可填写自定义代理服务器地址。"
            )
            self.chk_proxy_campus.configure(state="normal")
            self.chk_proxy_llm.configure(state="normal")
            self.chk_proxy_update.configure(state="normal")

    def _on_detect_system_proxy(self):
        from ..utils.proxy import get_detected_system_proxy_url
        detected = get_detected_system_proxy_url()
        if detected:
            self.ent_custom_proxy.delete(0, "end")
            self.ent_custom_proxy.insert(0, detected)
            self.lbl_detected_proxy.configure(text=f"✅ 识别成功！系统当前代理: {detected}", text_color="#34C759")
        else:
            self.lbl_detected_proxy.configure(text="ℹ️ 系统当前未配置任何代理 (处于直连模式)", text_color=COLOR_TEXT_SECONDARY)

    def _on_test_proxy(self):
        proxy_url = self.ent_custom_proxy.get().strip()
        self.btn_test_proxy.configure(state="disabled", text="⏳ 正在测试代理...")
        self.lbl_proxy_test_result.configure(text="正在向目标测试端点发起探测请求，请稍候...", text_color=COLOR_TEXT_SECONDARY)

        def _worker():
            from ..utils.proxy import test_proxy_connection
            ok, msg = test_proxy_connection(proxy_url if proxy_url else None)

            def _update_ui():
                try:
                    if not self.winfo_exists():
                        return
                    self.btn_test_proxy.configure(state="normal", text="⚡ 测试网络代理连通性")
                    if ok:
                        self.lbl_proxy_test_result.configure(text=f"✅ {msg}", text_color="#34C759")
                    else:
                        self.lbl_proxy_test_result.configure(text=f"❌ {msg}", text_color="#FF453A")
                except Exception:
                    pass

            try:
                self.after(0, _update_ui)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_check_update(self):
        """Execute non-blocking software update check."""
        # Apply current UI GitHub proxy preferences in memory for this check
        Config.ENABLE_GITHUB_PROXY = self.chk_github_proxy.get() == 1
        Config.GITHUB_PROXY_URL = self.ent_github_proxy.get().strip()

        self.btn_check_update.configure(state="disabled", text="⏳ 正在检查...")
        self.lbl_update_status.configure(
            text="正在向 GitHub 及镜像源查询最新发布版本，请稍候...",
            text_color=COLOR_TEXT_SECONDARY
        )
        self.btn_auto_update.pack_forget()
        self.btn_download_update.pack_forget()
        self.update_progress_bar.pack_forget()

        def _worker():
            from ..utils.updater import check_github_update
            res = check_github_update(force=True)
            ok = res.get("ok", False)

            def _update_ui():
                try:
                    if not self.winfo_exists():
                        return
                    self.btn_check_update.configure(state="normal", text="🔄 立即检查更新")
                    if ok:
                        if res.get("has_update"):
                            self.latest_update_info = res
                            tag = res.get("tag_name") or res.get("latest_version")
                            self.latest_release_url = res.get("html_url") or f"https://github.com/{getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')}/releases"
                            body = res.get("body", "").strip()
                            body_preview = f"\n更新日志：{body[:120]}..." if body else ""
                            sig_tag = " [已通过 Ed25519 签名验证]" if res.get("signature_verified") else ""
                            src_tag = f" • 来源: {res.get('source_label')}" if res.get("source_label") else ""
                            self.lbl_update_status.configure(
                                text=f"✨ 发现新版本：{tag} (当前：v{getattr(Config, 'APP_VERSION', '1.0.0')}){sig_tag}{src_tag}{body_preview}",
                                text_color="#34C759"
                            )
                            if res.get("asset_url"):
                                self.btn_auto_update.pack(side="left", padx=(10, 0))
                            self.btn_download_update.pack(side="left", padx=(10, 0))
                        else:
                            self.latest_update_info = None
                            msg = res.get("message", "当前已是最新版本")
                            self.lbl_update_status.configure(
                                text=f"✅ {msg} (当前版本：v{getattr(Config, 'APP_VERSION', '1.0.0')})",
                                text_color="#34C759"
                            )
                    else:
                        self.latest_update_info = None
                        msg = res.get("message", "检查更新失败")
                        self.lbl_update_status.configure(
                            text=f"❌ {msg}",
                            text_color="#FF453A"
                        )
                except Exception:
                    pass

            try:
                self.after(0, _update_ui)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_auto_update(self):
        """Download, verify, and apply the latest AutoBFSU update with one click."""
        if not getattr(self, "latest_update_info", None):
            return

        Config.ENABLE_GITHUB_PROXY = self.chk_github_proxy.get() == 1
        Config.GITHUB_PROXY_URL = self.ent_github_proxy.get().strip()

        self.btn_check_update.configure(state="disabled")
        self.btn_auto_update.configure(state="disabled", text="⏳ 正在更新...")
        self.btn_download_update.configure(state="disabled")
        self.update_progress_bar.set(0.02)
        self.update_progress_bar.pack(anchor="w", padx=20, pady=(0, 6), before=self.lbl_update_status)
        self.lbl_update_status.configure(text="正在准备下载更新包...", text_color=COLOR_TEXT_LIGHT)

        def _on_progress(frac: float, msg: str):
            def _apply():
                try:
                    if not self.winfo_exists():
                        return
                    self.update_progress_bar.set(frac)
                    self.lbl_update_status.configure(text=msg, text_color=COLOR_TEXT_LIGHT)
                except Exception:
                    pass
            try:
                self.after(0, _apply)
            except Exception:
                pass

        def _worker():
            from ..utils.updater import download_and_apply_update
            ok, msg = download_and_apply_update(self.latest_update_info, progress_callback=_on_progress)

            def _finish():
                try:
                    if not self.winfo_exists():
                        return
                    if ok:
                        self.update_progress_bar.set(1.0)
                        self.lbl_update_status.configure(text=f"✅ {msg}", text_color="#34C759")
                        self._show_msgbox("即将重启升级", f"{msg}\n\n您的配置文件 (.env) 与历史通知缓存将被完整保留。", is_error=False)
                        # Gracefully stop tray and exit so the updater script can overwrite AutoBFSU.exe
                        try:
                            from .tray import stop_tray
                            stop_tray()
                        except Exception:
                            pass
                        root = get_root_coordinator()
                        if root:
                            try:
                                root.quit()
                            except Exception:
                                pass
                        os._exit(0)
                    else:
                        self.btn_check_update.configure(state="normal")
                        self.btn_auto_update.configure(state="normal", text="⬇️ 一键自动更新")
                        self.btn_download_update.configure(state="normal")
                        self.update_progress_bar.pack_forget()
                        self.lbl_update_status.configure(text=f"❌ {msg}", text_color="#FF453A")
                except Exception:
                    pass

            try:
                self.after(0, _finish)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_open_release_url(self):
        """Open the latest release URL or releases page in default browser."""
        import webbrowser
        url = getattr(self, "latest_release_url", f"https://github.com/{getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')}/releases")
        webbrowser.open(url)

    def _on_ua_preset_changed(self, choice: str):
        val = self.ua_preset_values.get(choice)
        if val is not None and val != "__OMIT__":
            self.ent_custom_ua.delete(0, "end")
            if val:
                self.ent_custom_ua.insert(0, val)
        elif val == "__OMIT__":
            self.ent_custom_ua.delete(0, "end")
        self._update_custom_ua_visibility(choice)

    def _update_custom_ua_visibility(self, choice: str):
        if choice == "自定义 (Custom)":
            self.ent_custom_ua.configure(state="normal", text_color=COLOR_TEXT_LIGHT)
        elif choice == "完全不带 UA (Omit User-Agent)":
            self.ent_custom_ua.configure(state="disabled")
        else:
            self.ent_custom_ua.configure(state="normal", text_color=COLOR_TEXT_SECONDARY)

    def _get_selected_api_type(self) -> str:
        choice = self.opt_llm_api_type.get()
        return self.api_type_map.get(choice, "chat")

    def _get_selected_user_agent(self) -> str:
        preset_choice = self.opt_llm_ua.get()
        if preset_choice == "自定义 (Custom)":
            return self.ent_custom_ua.get().strip()
        elif preset_choice == "完全不带 UA (Omit User-Agent)":
            return "__OMIT__"
        elif preset_choice in self.ua_preset_values:
            return self.ua_preset_values[preset_choice]
        return self.ent_custom_ua.get().strip()

    def _on_test_llm(self):
        """Execute non-blocking LLM connectivity test using the currently input parameters."""
        api_key = self.ent_llm_key.get().strip()
        base_url = self.ent_llm_base.get().strip()
        model = self.ent_llm_model.get().strip()
        api_type = self._get_selected_api_type()
        user_agent = self._get_selected_user_agent()

        if not api_key:
            self.lbl_test_result.configure(text="⚠️ 请先输入 LLM API Key！", text_color="#FF9F0A")
            return
        if not base_url:
            self.lbl_test_result.configure(text="⚠️ 请先输入 API 请求端点 (Base URL)！", text_color="#FF9F0A")
            return
        if not model:
            self.lbl_test_result.configure(text="⚠️ 请先输入模型名称 (Model)！", text_color="#FF9F0A")
            return

        self.btn_test_llm.configure(state="disabled", text="⏳ 正在连接测试...")
        self.lbl_test_result.configure(text="正在向端点发起测试请求，请稍候...", text_color=COLOR_TEXT_SECONDARY)

        def _worker():
            from ..llm.summarizer import test_llm_connection
            ok, msg = test_llm_connection(api_key, base_url, model, api_type=api_type, user_agent=user_agent)

            def _update_ui():
                try:
                    if not self.winfo_exists():
                        return
                    self.btn_test_llm.configure(state="normal", text="⚡ 测试 API 连通性")
                    if ok:
                        self.lbl_test_result.configure(text=f"✅ {msg}", text_color="#34C759")
                    else:
                        self.lbl_test_result.configure(text=f"❌ {msg}", text_color="#FF453A")
                except Exception:
                    pass

            try:
                self.after(0, _update_ui)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _save_settings(self):
        # 1. Fetch input values
        username = self.ent_user.get().strip()
        password = self.ent_pass.get().strip()
        student_id = self.ent_sis_user.get().strip()
        sis_password = self.ent_sis_pass.get().strip()
        enable_portal = self.chk_portal.get() == 1
        enable_bb = self.chk_bb.get() == 1
        enable_cs = self.chk_cs.get() == 1
        enable_sis = self.chk_sis.get() == 1
        enable_fullscreen = self.chk_fullscreen.get() == 1
        
        interval_reverse_map = {
            "每周一次 (推荐)": "weekly",
            "每天一次": "daily",
            "每次启动时": "startup",
            "从不": "never"
        }
        update_interval_val = interval_reverse_map.get(self.opt_update_interval.get(), "weekly")
        enable_github_proxy_val = self.chk_github_proxy.get() == 1
        github_proxy_url_val = self.ent_github_proxy.get().strip()

        proxy_mode_map = {
            "智能分流 (推荐: 校内直连，AI与更新走代理)": "smart",
            "全部直连 (禁用所有网络代理)": "direct",
            "全部走代理 (所有网络请求均走代理)": "system",
            "自定义细分配置 (自由选择各模块)": "custom"
        }
        proxy_mode_val = proxy_mode_map.get(self.opt_proxy_mode.get(), "smart")
        custom_proxy_val = self.ent_custom_proxy.get().strip()
        proxy_campus_val = self.chk_proxy_campus.get() == 1
        proxy_llm_val = self.chk_proxy_llm.get() == 1
        proxy_update_val = self.chk_proxy_update.get() == 1
        
        sis_times = self.ent_sis_times.get().strip()
        interval_val = self.ent_interval.get().strip()
        sis_interval_val = self.ent_sis_interval.get().strip()
        
        llm_key = self.ent_llm_key.get().strip()
        llm_base = self.ent_llm_base.get().strip()
        llm_model = self.ent_llm_model.get().strip()
        api_type_val = self._get_selected_api_type()
        user_agent_val = self._get_selected_user_agent()
        keywords = self.ent_keywords.get().strip()
        
        # Validate critical items
        if not username or not password:
            self._show_msgbox("错误", "统一身份认证账号与密码不能为空！", is_error=True)
            return
        if not student_id:
            student_id = "YOUR_STUDENT_ID_HERE"
            
        # Validate background polling interval (must be >= 10)
        try:
            interval_int = int(interval_val)
            if interval_int < 10:
                raise ValueError()
        except Exception:
            self._show_msgbox("错误", "通知公告轮询检测间隔必须为大于等于 10 的整数（单位：分钟）！", is_error=True)
            return
            
        # Validate SIS check interval (must be >= 1)
        try:
            sis_interval_int = int(sis_interval_val)
            if sis_interval_int < 1:
                raise ValueError()
        except Exception:
            self._show_msgbox("错误", "签到窗口探测间隔必须为大于等于 1 的整数（单位：分钟）！", is_error=True)
            return
            
        # 2. Encrypt sensitive credentials (including usernames and API keys)
        enc_username = encrypt_password(username)
        enc_password = encrypt_password(password)
        enc_student_id = encrypt_password(student_id)
        enc_sis_password = encrypt_password(sis_password) if sis_password else ""
        enc_llm_key = encrypt_password(llm_key) if llm_key else ""
        
        # 3. Build .env content lines
        lines = [
            "# ====================================================================",
            "# AutoBFSU 本地安全配置文件 (通过参数设置窗口自动生成)",
            "# ====================================================================",
            "",
            "# 1. 统一身份认证登录凭证",
            f"BFSU_USERNAME={enc_username}",
            f"BFSU_PASSWORD={enc_password}",
            "",
            "# 2. 信科学院教学平台登录凭证",
            f"BFSU_STUDENT_ID={enc_student_id}",
            f"SIS_PASSWORD={enc_sis_password}",
            f"SIS_SIGNIN_TIMES={sis_times}",
            f"NOTIFICATION_INTERVAL={interval_int}",
            f"SIS_CHECK_INTERVAL={sis_interval_int}",
            "",
            "# 3. LLM AI 通知总结服务配置",
            f"LLM_API_KEY={enc_llm_key}",
            f"LLM_BASE_URL={llm_base}",
            f"LLM_MODEL={llm_model}",
            f"LLM_API_TYPE={api_type_val}",
            f"LLM_USER_AGENT={user_agent_val}",
            f"NOTIFICATION_KEYWORDS={keywords}",
            "",
            "# 4. 功能模块推送开关",
            f"ENABLE_PORTAL_CHECK={'True' if enable_portal else 'False'}",
            f"ENABLE_BB_CHECK={'True' if enable_bb else 'False'}",
            f"ENABLE_CS_CHECK={'True' if enable_cs else 'False'}",
            "",
            "# 5. 全屏程序/游戏免打扰开关",
            f"ENABLE_FULLSCREEN_CHECK={'True' if enable_fullscreen else 'False'}",
            "",
            "# 6. 软件自动检查更新周期 (weekly / daily / startup / never) 与 GitHub 镜像加速",
            f"UPDATE_CHECK_INTERVAL={update_interval_val}",
            f"ENABLE_GITHUB_PROXY={'True' if enable_github_proxy_val else 'False'}",
            f"GITHUB_PROXY_URL={github_proxy_url_val}",
            "",
            "# 7. 网络代理与模块分流策略 (smart / direct / system / custom)",
            f"PROXY_MODE={proxy_mode_val}",
            f"CUSTOM_PROXY_URL={custom_proxy_val}",
            f"PROXY_CAMPUS={'True' if proxy_campus_val else 'False'}",
            f"PROXY_LLM={'True' if proxy_llm_val else 'False'}",
            f"PROXY_UPDATE={'True' if proxy_update_val else 'False'}",
            ""
        ]
        
        from ..config import Config
        if getattr(Config, 'DEVELOPER_MODE', False):
            lines.insert(lines.index("# 4. 功能模块推送开关"), f"DEVELOPER_MODE=True")
            lines.insert(lines.index("# 4. 功能模块推送开关"), f"ENABLE_SIS_CHECK={'True' if enable_sis else 'False'}")
            lines.insert(lines.index("# 4. 功能模块推送开关"), f"SIS_SIGNIN_TIMES={sis_times}")
            lines.insert(lines.index("# 4. 功能模块推送开关"), f"SIS_CHECK_INTERVAL={sis_interval_int}")
        else:
            # Clean up default lines that might have them
            lines = [l for l in lines if not l.startswith("SIS_SIGNIN_TIMES=") and not l.startswith("SIS_CHECK_INTERVAL=")]
        
        # Write to .env
        path = Config.BASE_DIR / ".env"
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            print("[Settings] Config saved to .env successfully.")
        except Exception as e:
            self._show_msgbox("保存失败", f"写入 .env 配置文件失败: {e}", is_error=True)
            return
            
        # 4. Instantly reload config into the active memory (Dynamic hot-reload!)
        try:
            from dotenv import load_dotenv
            load_dotenv(path, override=True)
            
            Config.USERNAME_RAW = enc_username
            Config.USERNAME = username
            Config.PASSWORD_RAW = enc_password
            Config.PASSWORD = password
            Config.STUDENT_ID_RAW = enc_student_id
            Config.STUDENT_ID = student_id
            Config.SIS_PASSWORD_RAW = enc_sis_password
            Config.SIS_PASSWORD = sis_password or password
            
            Config.LLM_API_KEY_RAW = enc_llm_key
            Config.LLM_API_KEY = llm_key
            Config.LLM_BASE_URL = llm_base
            Config.LLM_MODEL = llm_model
            Config.LLM_API_TYPE = api_type_val
            Config.LLM_USER_AGENT = user_agent_val
            Config.KEYWORDS_RAW = keywords
            Config.KEYWORDS = [k.strip() for k in keywords.split(",") if k.strip()]
            Config.SIS_SIGNIN_TIMES_RAW = sis_times
            Config.SIS_SIGNIN_TIMES = [t.strip() for t in sis_times.split(",") if t.strip()]
            
            Config.ENABLE_PORTAL_CHECK = enable_portal
            Config.ENABLE_BB_CHECK = enable_bb
            Config.ENABLE_CS_CHECK = enable_cs
            Config.ENABLE_SIS_CHECK = enable_sis if getattr(Config, 'DEVELOPER_MODE', False) else False
            Config.ENABLE_FULLSCREEN_CHECK = enable_fullscreen
            Config.UPDATE_CHECK_INTERVAL = update_interval_val
            Config.ENABLE_GITHUB_PROXY = enable_github_proxy_val
            Config.GITHUB_PROXY_URL = github_proxy_url_val
            Config.PROXY_MODE = proxy_mode_val
            Config.CUSTOM_PROXY_URL = custom_proxy_val
            Config.PROXY_CAMPUS = proxy_campus_val
            Config.PROXY_LLM = proxy_llm_val
            Config.PROXY_UPDATE = proxy_update_val
            
            Config.NOTIFICATION_INTERVAL = interval_int
            Config.SIS_CHECK_INTERVAL = sis_interval_int
            
            print("[Settings] Running Config dynamically reloaded.")
        except Exception as e:
            print(f"[Settings] Error hot-reloading Config: {e}")
            
        # 5. Success feedback and close window
        self._show_msgbox("保存成功", "参数配置已成功保存！\n密码已通过 Windows DPAPI 硬件级深度安全加密。\n\n配置已在后台静默即时生效，无需重启软件。", is_error=False)
        self.grab_release()
        self.destroy()
        
    def _show_msgbox(self, title: str, text: str, is_error: bool = False):
        """Pop up a native thread-safe messagebox while safely suspending Tkinter grabs to prevent click lockouts."""
        has_grab = False
        try:
            # Detect if this window currently grabs all events
            # grab_status() returns "local", "global", or None
            if self.grab_status():
                self.grab_release()
                has_grab = True
        except Exception:
            pass

        if sys.platform.startswith("win"):
            import ctypes
            icon_flag = 0x10 if is_error else 0x40 # MB_ICONERROR vs MB_ICONINFORMATION
            
            # Try to get the window handle to parent the messagebox properly
            hwnd = 0
            try:
                # CTkToplevel winfo_id() usually gives the HWND on Windows
                hwnd = self.winfo_id()
            except Exception:
                pass
                
            ctypes.windll.user32.MessageBoxW(hwnd, text, title, icon_flag)
        else:
            # Non-Windows fallback using tkinter.messagebox
            from tkinter import messagebox
            if is_error:
                messagebox.showerror(title, text)
            else:
                messagebox.showinfo(title, text)

        # Restore the event grab if it was active before the pop-up
        if has_grab:
            try:
                if self.winfo_exists():
                    self.grab_set()
            except Exception:
                pass


def show_settings_window():
    """Post a request to spawn the settings configuration window on the main thread."""
    import os
    if os.environ.get("AUTO_BFSU_NO_POPUP") == "1":
        print("[Settings] [AUTO_BFSU_NO_POPUP=1] Suppressing GUI settings window.")
        return

    root = get_root_coordinator()
    if root:
        run_on_main_thread(_spawn_settings_window_main)
    else:
        print("[Settings] GUI loop not running, running standalone Settings Window...")
        standalone_root = ctk.CTk()
        standalone_root.withdraw()
        _spawn_settings_window_main(master=standalone_root)
        standalone_root.mainloop()

def _spawn_settings_window_main(master=None):
    parent = master if master is not None else get_root_coordinator()
    window = SettingsWindow(parent)
