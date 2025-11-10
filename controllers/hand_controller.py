import asyncio
import time
import logging
from utils.config import *
import rospy
import numpy as np
from std_msgs.msg import Float32MultiArray
import yaml

class DualHandController:
    """双手协同控制器"""
    def __init__(self):
        self.logger = logging.getLogger("HandController")
        self.client_left = None
        self.client_right = None
        
        # ROS发布器（与文档1使用相同的topic名字）
        self.left_hand_pub = None
        self.right_hand_pub = None
        
        # 高频发布任务控制
        self.publish_task = None
        self.is_publishing = False

    def init_ros(self):
        """初始化ROS节点和发布器"""
        # 初始化ROS节点（如果尚未初始化）
        try:
            rospy.init_node('brainhand_dual_controller', anonymous=True)
            self.logger.info("ROS节点初始化成功")
        except:
            self.logger.info("ROS节点已初始化或初始化失败")
        
        # 创建发布器（与文档1使用相同的topic名字）
        self.left_hand_pub = rospy.Publisher('/brainhand/left/position', Float32MultiArray, queue_size=10)
        self.right_hand_pub = rospy.Publisher('/brainhand/right/position', Float32MultiArray, queue_size=10)
        
        # 等待发布器建立连接
        rospy.sleep(0.1)
        self.logger.info("ROS发布器初始化完成")

    def publish_hand_state(self, hand_side, positions):
        """
        发布灵巧手状态到ROS topic（与文档1相同的实现）
        """
        try:
            msg = Float32MultiArray()
            msg.data = positions
            
            if hand_side == "left":
                self.left_hand_pub.publish(msg)
            else:
                self.right_hand_pub.publish(msg)
                
        except Exception as e:
            self.logger.error(f"发布{hand_side}手状态失败: {e}")

    async def high_frequency_publish(self):
        """
        高频发布状态（目标100Hz）- 模仿文档1的实现
        """
        publish_interval = 0.01  # 100Hz
        index = 0
        error_count = 0
        max_errors = 10
        
        self.logger.info("启动高频状态发布任务")
        
        while self.is_publishing:
            try:
                index += 1
                start_time = time.perf_counter()
                
                # 并行获取双手状态
                left_status_future = self.client_left.get_motor_status(LEFT_ID)
                right_status_future = self.client_right.get_motor_status(RIGHT_ID)
                
                left_status, right_status = await asyncio.gather(
                    left_status_future, right_status_future, 
                    return_exceptions=True  # 避免一个设备失败影响另一个
                )
                
                # 发布左手状态
                if not isinstance(left_status, Exception):
                    self.publish_hand_state("left", left_status.positions)
                else:
                    self.logger.warning(f"获取左手状态失败: {left_status}")
                    error_count += 1
                
                # 发布右手状态
                if not isinstance(right_status, Exception):
                    self.publish_hand_state("right", right_status.positions)
                else:
                    self.logger.warning(f"获取右手状态失败: {right_status}")
                    error_count += 1
                
                # 计算耗时和实际频率
                cost_ms = (time.perf_counter() - start_time) * 1000
                actual_freq = 1.0 / (time.perf_counter() - start_time) if (time.perf_counter() - start_time) > 0 else 0
                
                # 每100次打印一次性能日志
                if index % 100 == 0:
                    self.logger.debug(f"高频发布 - 循环: {index}, 耗时: {cost_ms:.2f}ms, 实际频率: {actual_freq:.1f}Hz, 错误计数: {error_count}")
                
                # 重置错误计数
                if error_count >= max_errors:
                    self.logger.error(f"错误计数达到上限 {max_errors}，重启发布任务")
                    error_count = 0
                    await asyncio.sleep(0.1)  # 短暂休息后继续
                
                # 精确睡眠控制频率
                elapsed = time.perf_counter() - start_time
                sleep_time = max(0, publish_interval - elapsed)
                if sleep_time > 0:
                    await asyncio.sleep(sleep_time)
                
            except asyncio.CancelledError:
                self.logger.info("高频发布任务被取消")
                break
            except Exception as e:
                self.logger.error(f"高频发布任务错误: {e}")
                error_count += 1
                await asyncio.sleep(0.1)  # 出错时短暂睡眠

    async def start_high_frequency_publish(self):
        """启动高频发布任务"""
        if self.is_publishing:
            self.logger.warning("高频发布任务已在运行")
            return
        
        self.is_publishing = True
        self.publish_task = asyncio.create_task(self.high_frequency_publish())
        self.logger.info("高频发布任务已启动")

    async def stop_high_frequency_publish(self):
        """停止高频发布任务"""
        if not self.is_publishing:
            self.logger.warning("高频发布任务未在运行")
            return
        
        self.is_publishing = False
        if self.publish_task and not self.publish_task.done():
            self.publish_task.cancel()
            try:
                await asyncio.wait_for(self.publish_task, timeout=2.0)
            except asyncio.TimeoutError:
                self.logger.warning("高频发布任务取消超时")
            except asyncio.CancelledError:
                self.logger.info("高频发布任务已取消")
        
        self.logger.info("高频发布任务已停止")

    async def configure_turbo_mode(self, client, slave_id):
        """
        配置Turbo模式
        """
        try:
            # 设置Turbo模式开关
            await client.set_turbo_mode_enabled(slave_id, True)
            
            # 获取并显示Turbo模式状态
            turbo_mode = await client.get_turbo_mode_enabled(slave_id)
            if turbo_mode:
                self.logger.info("Turbo mode: enabled")
            else:
                self.logger.info("Turbo mode: disabled")
            
            # 配置Turbo参数
            turbo_interval = 1  # Turbo间隔时间（毫秒）
            turbo_duration = 3000  # Turbo持续时间（毫秒）
            turbo_conf = libstark.TurboConfig(turbo_interval, turbo_duration)
            await client.set_turbo_config(slave_id, turbo_conf)
            
            # 获取并显示Turbo配置
            turbo_conf = await client.get_turbo_config(slave_id)
            self.logger.info(f"Turbo conf: {turbo_conf.description}")
            return True
        except Exception as e:
            self.logger.error(f"配置Turbo模式失败: {e}")
            return False

    async def connect(self):
        """连接灵巧手"""
        # 初始化ROS
        self.init_ros()
        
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
        
        # 设置力量等级和Turbo模式
        await asyncio.gather(
            self._configure_force(self.client_left, LEFT_ID),
            self._configure_force(self.client_right, RIGHT_ID),
            self.configure_turbo_mode(self.client_left, LEFT_ID),
            self.configure_turbo_mode(self.client_right, RIGHT_ID)
        )
        
        # 启动高频发布
        await self.start_high_frequency_publish()
    
    async def dual_move(self, motion_type):
        """双手协同运动（在运动期间保持高频发布）"""
        if not self.is_publishing:
            self.logger.warning("高频发布未运行，运动数据可能无法实时发布")
        
        # 设置力量等级 + 配置Turbo模式
        await asyncio.gather(
            self.client_left.set_force_level(LEFT_ID, FORCE_LEVEL),
            self.client_right.set_force_level(RIGHT_ID, FORCE_LEVEL)
        )
        
        if motion_type == "pre_grasp":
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
            self.logger.info("release运动完成...")
        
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
        # 停止高频发布
        await self.stop_high_frequency_publish()
        
        # 关闭设备连接
        if self.client_left:
            await self.client_left.modbus_close()
            self.logger.info("左手设备连接已关闭")
        
        if self.client_right:
            await self.client_right.modbus_close()
            self.logger.info("右手设备连接已关闭")

    async def move_with_speed(self, client, slave_id, positions, speed=50):
        """
        直接速度控制移动函数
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
        
        # 根据速度计算总时间
        if speed > 0:
            base_time = 1.0
            duration = max_distance * base_time / (speed * 1.0)
        else:
            duration = 1.0
        
        # 限制最短和最长移动时间
        duration = max(0.2, min(duration, 10.0))
        
        self.logger.debug(f"速度: {speed} -> 移动时间: {duration:.2f}秒 | 最大移动距离: {max_distance}")
        
        # 计算步数和延迟时间
        steps = max(3, int(duration * 10))
        step_delay = duration / steps
        
        for step in range(1, steps + 1):
            # 计算过渡位置
            interp_positions = [
                int(start_positions[i] + (positions[i] - start_positions[i]) * step / steps)
                for i in range(6)
            ]
            
            # 设置中间位置
            await client.set_finger_positions(slave_id, interp_positions)
            
            # 等待步长时间
            await asyncio.sleep(step_delay)
        
        # 确保到达最终位置
        await client.set_finger_positions(slave_id, positions)
        self.logger.debug(f"到达目标位置: {positions}")

# 使用示例
async def main():
    """主函数示例"""
    controller = DualHandController()
    
    try:
        # 连接设备并启动高频发布
        await controller.connect()
        
        # 执行各种运动（运动期间位置数据会自动发布到ROS topic）
        await controller.dual_move("pre_grasp")
        await asyncio.sleep(1)
        
        await controller.dual_move("grasp")
        await asyncio.sleep(1)
        
        # 保持运行以持续发布数据
        await asyncio.sleep(10)
        
    except Exception as e:
        controller.logger.error(f"控制器运行错误: {e}")
    finally:
        await controller.disconnect()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("用户中断程序执行")