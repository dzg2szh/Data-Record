import asyncio
import time
import logging
from utils.config import *

class DualHandController:
    """双手协同控制器"""
    def __init__(self):
        self.logger = logging.getLogger("HandController")
        self.client_left = None
        self.client_right = None

    async def configure_turbo_mode(self, client, slave_id):
        """
        配置Turbo模式

        Turbo模式可以提高设备的响应速度和性能。

        Args:
            client: Modbus客户端实例
            slave_id: 设备从站ID
        """
        # 设置Turbo模式开关（可选）
        await client.set_turbo_mode_enabled(slave_id, True)   # 开启Turbo模式
        # await client.set_turbo_mode_enabled(slave_id, False)  # 关闭Turbo模式

        # 获取并显示Turbo模式状态
        turbo_mode = await client.get_turbo_mode_enabled(slave_id)
        if turbo_mode:
            logger.info("Turbo mode: enabled")
        else:
            logger.info("Turbo mode: disabled")

        # 配置Turbo参数（可选）
        logger.debug("set_turbo_conf")
        # turbo_interval = 2000  # Turbo间隔时间（毫秒）
        turbo_interval = 1  # Turbo间隔时间（毫秒）
        turbo_duration = 3000  # Turbo持续时间（毫秒）
        turbo_conf = libstark.TurboConfig(turbo_interval, turbo_duration)
        await client.set_turbo_config(slave_id, turbo_conf)
        
        # 获取并显示Turbo配置
        turbo_conf = await client.get_turbo_config(slave_id)
        logger.info(f"Turbo conf: {turbo_conf.description}")
    
    async def connect(self):
        """连接灵巧手"""
        # 初始化库
        libstark.init_config(
            libstark.StarkHardwareType.Revo1Basic,
            libstark.StarkProtocolType.Modbus
        )
        
        # 打开设备
        self.logger.info(f"打开左手设备: {LEFT_PORT}")
        self.client_left = await libstark.modbus_open(LEFT_PORT, BAUDRATE)
        
        self.logger.info(f"打开右手设备: {RIGHT_PORT}")
        self.client_right = await libstark.modbus_open(RIGHT_PORT, BAUDRATE)
        
        # 设置力量等级
        await asyncio.gather(
            self._configure_force(self.client_left, LEFT_ID),
            self._configure_force(self.client_right, RIGHT_ID)
        )
    
    async def dual_move(self, motion_type):
        """双手协同运动"""
        # 设置力量等级 + 配置Turbo模式
        await asyncio.gather(
            self.client_left.set_force_level(LEFT_ID, FORCE_LEVEL),
            self.client_right.set_force_level(RIGHT_ID, FORCE_LEVEL),
            self.configure_turbo_mode(self.client_left, LEFT_ID),
            self.configure_turbo_mode(self.client_right, RIGHT_ID)
        )
        
        if motion_type == "pre_grasp":
        # 执行运动
            self.logger.info("开始pre_grasp运动...")
            await asyncio.gather(
                self._move_hand(self.client_left, LEFT_ID, PRE_GRASP_POS, PRE_GRASP_SPEED),
                self._move_hand(self.client_right, RIGHT_ID, PRE_GRASP_POS, PRE_GRASP_SPEED)
        )
            self.logger.info("pre_grasp运动完成...")
        elif motion_type == "grasp":
            self.logger.info("开始grasp运动...")
            await asyncio.gather(
                self._move_hand(self.client_left, LEFT_ID, GRASP_POS, GRASP_SPEED),
                self._move_hand(self.client_right, RIGHT_ID, GRASP_POS, GRASP_SPEED)
        )
            self.logger.info("grasp运动完成...")
        elif motion_type == "pre_release":
            self.logger.info("开始pre_release运动...")
            self.logger.info(f"PRE_RELEASE_POS:{PRE_RELEASE_POS}")
            await asyncio.gather(
                self._move_hand(self.client_left, LEFT_ID, PRE_RELEASE_POS, PRE_RELEASE_SPEED),
                self._move_hand(self.client_right, RIGHT_ID, PRE_RELEASE_POS, PRE_RELEASE_SPEED)
        )
            self.logger.info("pre_release运动完成...")
        elif motion_type == "release":
            self.logger.info("开始release运动...")
            self.logger.info(f"RELEASE_POS:{RELEASE_POS}")
            await asyncio.gather(
                self._move_hand(self.client_left, LEFT_ID, RELEASE_POS, RELEASE_SPEED),
                self._move_hand(self.client_right, RIGHT_ID, RELEASE_POS, RELEASE_SPEED)
        )
            self.logger.info("pre_release运动完成...")
        
        # 等待动作完成
        results = await asyncio.gather(
            self._wait_for_motion(),
            self._wait_for_motion()
        )
        
        return all(results)
    
    async def _configure_force(self, client, hand_id):
        """配置灵巧手力量等级"""
        await client.set_force_level(hand_id, FORCE_LEVEL)
        level = await client.get_force_level(hand_id)
        self.logger.info(f"灵巧手 {hand_id} 力量等级: {level}")
    
    async def _move_hand(self, client, hand_id, positions, speed):
        """控制单灵巧手运动"""
        await self.move_with_speed(client, hand_id, positions, speed)
    
    async def _wait_for_motion(self):
        """等待动作完成"""
        start_time = time.time()
        while True:
            await asyncio.sleep(0.1)
            if time.time() - start_time > GRASP_TIMEOUT:
                return True
    
    async def disconnect(self):
        """断开灵巧手连接"""
        if self.client_left:
            await self.client_left.modbus_close()
            self.logger.info("左手设备连接已关闭")
        
        if self.client_right:
            await self.client_right.modbus_close()
            self.logger.info("右手设备连接已关闭")

    async def move_with_speed(self, client, slave_id, positions, speed=50):
        """
        直接速度控制移动函数
        
        参数：
        - positions: 目标位置列表(0-100范围)
        - speed: 移动速度 (1-100, 值越大越快)
        """
        # 获取当前位置
        status = await client.get_motor_status(slave_id)
        start_positions = list(status.positions)
        
        # 计算各手指需要移动的距离
        distances = [
            abs(positions[i] - start_positions[i])
            for i in range(6)
        ]
        
        # 找出最大移动距离（决定总运动时间）
        max_distance = max(distances)
        
        # 根据速度计算总时间（速度越大，所需时间越短）
        if speed > 0:
            base_time = 1.0  # 3秒移动100单位的标准参考时间
            duration = max_distance * base_time / (speed * 1.0)
        else:
            duration = 1.0  # 避免除零错误
        
        # 限制最短和最长移动时间
        duration = max(0.2, min(duration, 10.0))
        
        logger.debug(f"速度: {speed} -> 移动时间: {duration:.2f}秒 | 最大移动距离: {max_distance}")
        
        # 计算步数和延迟时间
        steps = max(3, int(duration * 10))  # 每0.1秒一步
        step_delay = duration / steps
        
        for step in range(1, steps + 1):
            # 计算过渡位置
            interp_positions = [
                int(start_positions[i] + (positions[i] - start_positions[i]) * step / steps)
                for i in range(6)
            ]
            
            # 设置中间位置
            await client.set_finger_positions(slave_id, interp_positions)
            
            # 显示调试信息（仅第一和最后一步）
            if step == 1 or step == steps:
                logger.debug(f"移动步进 #{step}/{steps}: 位置 {interp_positions}")
            
            # 等待步长时间
            await asyncio.sleep(step_delay)
        
        # 确保到达最终位置
        await client.set_finger_positions(slave_id, positions)
        logger.debug(f"到达目标位置: {positions}")