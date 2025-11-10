#!/usr/bin/env python3
import asyncio
import logging
from utils.config import *
from utils.keyboard_utils import KeyboardController
from controllers.arm_controller import DualArmController
from controllers.hand_controller import DualHandController
from controllers.state_machine import ValveOperationStateMachine

logger = logging.getLogger("MainController")

async def main():
    """主程序入口"""
    # 初始化系统
    logger.info("===== 双机械臂控制系统启动 =====")
    shutdown_event = asyncio.Event()
    
    try:
        # 初始化控制器
        keyboard_ctrl = KeyboardController(shutdown_event)
        arm_ctrl = DualArmController()
        hand_ctrl = DualHandController()
        
        # 连接设备
        await asyncio.gather(
            arm_ctrl.connect(),
            hand_ctrl.connect()
        )

        keyboard_ctrl.register_robot(arm_ctrl.left_robot, arm_ctrl.right_robot)  # 新增行，确保arm_ctrl被注册
        logger.info("机械臂控制器已注册到键盘控制器")  # 可选：添加日志确认
        
        # 初始化状态机
        state_machine = ValveOperationStateMachine(
            arm_ctrl=arm_ctrl,
            hand_ctrl=hand_ctrl,
            shutdown_event=shutdown_event
        )
        
        # 启动任务
        tasks = [
            keyboard_ctrl.start(),
            state_machine.run()
        ]
        
        # 运行主循环
        await asyncio.gather(*tasks)
        
    except Exception as e:
        logger.exception(f"系统异常: {e}")
    finally:
        # 系统清理
        logger.info("===== 系统清理 =====")
        await asyncio.gather(
            arm_ctrl.disconnect(),
            hand_ctrl.disconnect()
        )
        logger.info("===== 程序结束 =====")

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("程序被用户中断")