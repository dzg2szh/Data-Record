from pynput.keyboard import Listener
import asyncio
import logging
import threading

class KeyboardController:
    """键盘事件控制器"""
    def __init__(self, shutdown_event):
        self.logger = logging.getLogger("KeyboardController")
        self.shutdown_event = shutdown_event
        self.robots = []
        self.listener = None
        self.event_loop = asyncio.get_event_loop()  # 获取主事件循环
    
    def register_robot(self, left_robot, right_robot):
        """注册机器人实例"""
        self.robots.append(left_robot)
        self.robots.append(right_robot)
        self.logger.info(f"键盘注册的机器人：{self.robots}")
        
    def _on_press(self, key):
        """线程安全的按键处理"""
        try:
            if key.char == 'q' or key.char == 'Q':
                self.logger.info("检测到退出指令")
                self.shutdown_event.set()
            
            # 关键修复：通过事件循环调度命令
            elif key.char == '0':
                self._safe_execute_command("ResumeMotion")
            elif key.char == '7':
                self._safe_execute_command("PauseMotion")
            elif key.char == '8':
                self._safe_execute_command("StopMotion")
                
        except AttributeError:
            pass

    def _safe_execute_command(self, command_name):
        """线程安全的命令执行"""
        self.logger.info(f"执行命令: {command_name}")
        for robot in self.robots:
            # 核心修复：将命令提交到主事件循环
            asyncio.run_coroutine_threadsafe(
                self._async_robot_command(robot, command_name),
                self.event_loop
            )

    async def _async_robot_command(self, robot, command_name):
        """在事件循环中执行阻塞命令"""
        loop = asyncio.get_running_loop()
        try:
            # 双重隔离：后台线程+超时保护
            await asyncio.wait_for(
                loop.run_in_executor(None, getattr(robot, command_name)),
                timeout=5.0
            )
        except asyncio.TimeoutError:
            self.logger.error(f"命令 {command_name} 执行超时")
        except Exception as e:
            self.logger.error(f"命令失败: {command_name} | 错误: {e}")
    
    async def start(self):
        """启动键盘监听器"""
        self.logger.info("启动键盘监听器")
        
        # 打印操作指南
        instructions = """
        === 机械臂控制系统操作指南 ===
        按键功能:
        - 0: 继续机械臂运动
        - 7: 暂停机械臂运动
        - 8: 终止机械臂运动
        - Q: 退出程序
        """
        self.logger.info(instructions)
        
        # 启动监听线程
        threading.Thread(
            target=self._run_listener, 
            daemon=True
        ).start()
    
    def _run_listener(self):
        """运行监听器（在单独线程中）"""
        with Listener(on_press=self._on_press) as listener:
            while not self.shutdown_event.is_set():
                pass
            listener.stop()