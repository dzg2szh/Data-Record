import asyncio
import logging
from utils.config import *

class ValveOperationStateMachine:
    """阀门操作状态机"""
    def __init__(self, arm_ctrl, hand_ctrl, shutdown_event):
        self.arm_ctrl = arm_ctrl
        self.hand_ctrl = hand_ctrl
        self.shutdown_event = shutdown_event
        self.logger = logging.getLogger("StateMachine")
        # 新增时间控制参数
        self.APPROACH_DELAY = 1.0    # 手部动作延迟(秒)
        self.RETURN_DELAY = 4.0     # 手部动作延迟(秒)
        self.POST_ACTION_WAIT = 1.0  # 动作后等待(秒)
        self.MOTION_TIMEOUT = 10.0    # 最长等待时间(秒)
        
        # 状态定义
        self.STATES = {
            "INIT": self.state_init,
            "APPROACH_VALVE": self.state_approach_valve,
            "PRE_GRASP": self.state_pre_grasp,
            "GRASP_VALVE": self.state_grasp_valve,
            "ROTATE_VALVE": self.state_rotate_valve,
            "RELEASE_VALVE": self.state_release_valve,

            "MOVE_UP": self.state_move_up,
            "ROTATE_NEXT": self.state_rotate_next,
            "MOVE_DOWN": self.state_move_down,


            # "MOVE_NEXT_POINT": self.state_move_next_point,

            "RETURN_HOME": self.state_return_home,
            "COMPLETE": self.state_complete,
            "ERROR": self.state_error
        }
        
        # 状态转移表
        self.TRANSITIONS = {
            "INIT": ["APPROACH_VALVE"],
            "APPROACH_VALVE": ["GRASP_VALVE", "ERROR"],
            # "PRE_GRASP": ["GRASP_VALVE", "ERROR"],

            "GRASP_VALVE": ["ROTATE_VALVE", "ERROR"],
            
            "ROTATE_VALVE": ["RELEASE_VALVE", "ERROR"],
            "RELEASE_VALVE": ["MOVE_UP", "RETURN_HOME", "ERROR"],

            "MOVE_UP": ["ROTATE_NEXT", "ERROR"],  # 新增
            "ROTATE_NEXT": ["MOVE_DOWN", "ERROR"],  # 新增
            "MOVE_DOWN": ["GRASP_VALVE", "ERROR"],  # 新增

            # "MOVE_NEXT_POINT": ["GRASP_VALVE", "ERROR"],

            "RETURN_HOME": ["COMPLETE", "ERROR"],
            "COMPLETE": [],
            "ERROR": []
        }
        
        self.current_state = "INIT"
        self.valve_index = 0

    async def run(self):
        """运行状态机"""
        self.logger.info("===== 阀门操作状态机启动 =====")
        
        while not self.shutdown_event.is_set():
            # 执行当前状态
            next_state = await self.STATES[self.current_state]()
            
            # 检查状态转移是否合法
            if next_state in self.TRANSITIONS[self.current_state]:
                self.logger.info(f"状态转移: {self.current_state} -> {next_state}")
                self.current_state = next_state
            else:
                self.logger.error(f"无效状态转移: {self.current_state} -> {next_state}")
                self.current_state = "ERROR"
            
            # 完成或错误状态退出循环
            if self.current_state in ["COMPLETE", "ERROR"]:
                break
            
            await asyncio.sleep(0.1)
    
    # ===== 状态处理函数 =====
    async def state_init(self):
        """初始状态"""
        self.logger.info("初始状态: 系统准备就绪")
        return "APPROACH_VALVE"

    async def state_approach_valve(self):
        """接近阀门状态"""
        self.logger.info("===== 状态: 接近阀门 =====")
        self.logger.info(f"APPROACH_POS_LEFT阀门点位: {APPROACH_POS_LEFT}")
        self.logger.info(f"APPROACH_POS_RIGHT阀门点位: {APPROACH_POS_RIGHT}")

        # 1. 创建主任务（机械臂移动）
        self.logger.info("===== 创建arm_task =====")
        arm_task = asyncio.create_task(
            self.arm_ctrl.dual_move_point(APPROACH_POS_LEFT, APPROACH_POS_RIGHT)
        )
        
        # 2. 创建延迟启动的并行任务（手部预抓）
        async def delayed_pre_grasp():
            await asyncio.sleep(self.APPROACH_DELAY)  # 1秒延迟
            self.logger.info("手部预抓任务开始执行")
            return await self.hand_ctrl.dual_move("pre_grasp")
        
        self.logger.info("===== 创建hand_task =====")
        hand_task = asyncio.create_task(delayed_pre_grasp())

        
        self.logger.info("===== 启动arm_task、hand_task =====")
        # 3. 并发执行两个任务
        arm_success, hand_success = await asyncio.gather(arm_task, hand_task)

        # 4. 等待额外1秒（需求2）
        await asyncio.sleep(1.0)
        
        if arm_success and hand_success:
            return "GRASP_VALVE"
        return "ERROR"

    async def state_pre_grasp(self):
        """此状态将被移除，功能合并到approach_valve中"""
        # 状态机中删除此状态
        pass


    async def state_grasp_valve(self):
        """抓取阀门状态"""
        self.logger.info(f"===== 状态: 抓取阀门 {self.valve_index+1} =====")
        
        # 执行抓取
        success = await self.hand_ctrl.dual_move("grasp")
        
        if success and not self.shutdown_event.is_set():
            return "ROTATE_VALVE"
        return "ERROR"

    async def state_rotate_valve(self):
        """旋转阀门状态"""
        self.logger.info(f"===== 状态: 旋转阀门 {self.valve_index+1} =====")
        
        # 执行旋转动作
        success = await self.arm_ctrl.dual_move_arc(ARC_POS_LEFT2, ARC_JOINT_LEFT2, ARC_POS_LEFT3, ARC_JOINT_LEFT3, 
                                                ARC_POS_RIGHT2, ARC_JOINT_RIGHT2, ARC_POS_RIGHT3, ARC_JOINT_RIGHT3)
        
        if success and not self.shutdown_event.is_set():
            return "RELEASE_VALVE"
        return "ERROR"

    async def state_release_valve(self):
        """释放阀门状态"""
        self.logger.info(f"===== 状态: 释放阀门 {self.valve_index+1} =====")
        
        # 松开阀门；无论是否还有下一圈阀门选拧任务，都需要先把手松开一大部分
        success = await self.hand_ctrl.dual_move("pre_release")
        
        if not success:
            return "ERROR"
        
        # 检查是否还有更多阀门
        self.valve_index += 1
        if self.valve_index < VALVE_POINTS:
            return "MOVE_UP"  # 进入抬高手臂状态
        return "RETURN_HOME"  # 所有阀门操作完成
    







    async def state_move_up(self):
        """抬高手臂状态"""
        self.logger.info("===== 状态: 抬高手臂3cm =====")
        success = await self.arm_ctrl.dual_move_linear(UP_POS_LEFT, UP_JOINT_LEFT, UP_POS_RIGHT, UP_JOINT_RIGHT)
        return "ROTATE_NEXT" if success else "ERROR"

    async def state_rotate_next(self):
        """逆时针旋转阀门状态"""
        self.logger.info("===== 状态: 逆时针旋转阀门 =====")
        success = await self.arm_ctrl.dual_move_arc(ARC_POS_LEFT2_SECOND, ARC_JOINT_LEFT2_SECOND, ARC_POS_LEFT3_SECOND, ARC_JOINT_LEFT3_SECOND,
                                                    ARC_POS_RIGHT2_SECOND, ARC_JOINT_RIGHT2_SECOND, ARC_POS_RIGHT3_SECOND, ARC_JOINT_RIGHT3_SECOND)
        return "MOVE_DOWN" if success else "ERROR"

    async def state_move_down(self):
        """降低手臂状态"""
        self.logger.info("===== 状态: 降低手臂3cm =====")
        success = await self.arm_ctrl.dual_move_linear(DOWN_POS_LEFT, DOWN_JOINT_LEFT, DOWN_POS_RIGHT, DOWN_JOINT_RIGHT)
        return "GRASP_VALVE" if success else "ERROR"






    async def state_return_home(self):
        """返回初始位置状态"""
        self.logger.info("===== 状态: 返回初始位置 =====")

        # 1. 创建主任务（机械臂移动）
        self.logger.info("===== 创建arm_task =====")
        arm_task = asyncio.create_task(
            self.arm_ctrl.dual_move_point(HOME_POS_LEFT, HOME_POS_RIGHT)
        )
        
        # 2. 创建延迟启动的并行任务（手部预抓）
        async def delayed_pre_grasp():
            await asyncio.sleep(self.RETURN_DELAY)  # 1秒延迟
            self.logger.info("手部返回释放任务开始执行")
            return await self.hand_ctrl.dual_move("release")
        
        self.logger.info("===== 创建hand_task =====")
        hand_task = asyncio.create_task(delayed_pre_grasp())

        
        self.logger.info("===== 启动arm_task、hand_task =====")
        # 3. 并发执行两个任务
        arm_success, hand_success = await asyncio.gather(arm_task, hand_task)
        
        if arm_success and hand_success and not self.shutdown_event.is_set():
            return "COMPLETE"
        return "ERROR"

    async def state_complete(self):
        """完成状态"""
        self.logger.info("===== 阀门操作任务完成! =====")
        return "COMPLETE"

    async def state_error(self):
        """错误状态"""
        self.logger.error("===== 系统进入错误状态 =====")
        return "ERROR"