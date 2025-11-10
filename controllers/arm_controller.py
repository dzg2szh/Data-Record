import asyncio
import logging
from utils.config import *
import Robot

class DualArmController:
    """双臂协同控制器"""
    def __init__(self):
        self.logger = logging.getLogger("ArmController")
        self.left_robot = None
        self.right_robot = None
        self.valve_index_point = 0
        self.valve_index_arc = 0
    
    async def connect(self):
        """连接机械臂"""
        self.logger.info(f"连接左臂机器人: {ROBOT_LEFT_IP}")
        self.left_robot = Robot.RPC(ROBOT_LEFT_IP)
        
        self.logger.info(f"连接右臂机器人: {ROBOT_RIGHT_IP}")
        self.right_robot = Robot.RPC(ROBOT_RIGHT_IP)
        
        # 设置初始速度
        self.left_robot.SetSpeed(ARM_SPEED)
        self.right_robot.SetSpeed(ARM_SPEED)
        self.logger.info(f"left_robot速度: {ARM_SPEED}")
        self.logger.info(f"right_robot速度: {ARM_SPEED}")

    
    async def _async_move_arm_point(self, robot, target_pos):
        """安全异步执行单臂运动"""
        loop = asyncio.get_running_loop()
        # 关键修复：确保阻塞调用完全隔离
        return await loop.run_in_executor(
            None, 
            lambda: robot.MoveCart(target_pos, TOOL, USER, BLENDT)
        )
    
    async def _async_move_arm_arc(self, robot, pos2, joint2, pos3, joint3):
        """安全异步执行单臂运动"""
        loop = asyncio.get_running_loop()
        # 关键修复：确保阻塞调用完全隔离
        return await loop.run_in_executor(
            None, 
            lambda: robot.MoveC(desc_pos_p=pos2, tool_p=TOOL, user_p=USER,
                    joint_pos_p=joint2, joint_pos_t=joint3,
                        desc_pos_t=pos3, tool_t=TOOL, user_t=USER, blendR=BLENDR)
        )
    
    async def _async_move_arm_linear(self, robot, target_pos, joint):
        """安全异步执行单臂运动"""
        loop = asyncio.get_running_loop()
        # 关键修复：确保阻塞调用完全隔离
        return await loop.run_in_executor(
            None, 
            lambda: robot.MoveL(desc_pos=target_pos, tool=TOOL, user=USER, joint_pos=joint, vel=VEL, blendR=BLENDR)
        )




    async def dual_move_point(self, target_left_pos, target_right_pos):
        self.logger.info("开始双臂协同---点到点---运动...")
        # 并行执行运动命令
        left_task = self._async_move_arm_point(self.left_robot, target_left_pos)
        right_task = self._async_move_arm_point(self.right_robot, target_right_pos)
        rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
        
        self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
        return all([rtnLeft == 0, rtnRight == 0])

    async def dual_move_arc(self, left_pos1, left_joint1, left_pos2, left_joint2, right_pos1, right_joint1, right_pos2, right_joint2,):
        self.logger.info("开始双臂协同---圆弧---运动...")
        # 并行执行运动命令
        left_task = self._async_move_arm_arc(self.left_robot, left_pos1, left_joint1, left_pos2, left_joint2)
        right_task = self._async_move_arm_arc(self.right_robot, right_pos1, right_joint1, right_pos2, right_joint2)
        rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
        
        self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
        return all([rtnLeft == 0, rtnRight == 0])

    async def dual_move_linear(self, target_left_pos, left_joint, target_right_pos, right_joint):
        self.logger.info("开始双臂协同---直线---运动...")
        
        # 并行执行运动命令
        left_task = self._async_move_arm_linear(self.left_robot, target_left_pos, left_joint)
        right_task = self._async_move_arm_linear(self.right_robot, target_right_pos, right_joint)
        
        rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
        
        self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
        return all([rtnLeft == 0, rtnRight == 0])






    # async def dual_move(self, motion_type="point_to_point"):
    #     """
    #     执行双臂协同运动
    #     motion_type 可选值:
    #       - "point_to_point": 点到点运动（默认）
    #       - "arc": 圆弧运动
    #       - "linear": 直线运动
    #     """
        
    #     try:
    #         if motion_type == "point_to_point":
    #             self.logger.info("开始双臂协同---点到点---运动...")
                
    #             # 点到点运动对应两个阶段：1.原点->阀门初始点；2.最后一圈结束的阀门点->原点
    #             self.valve_index_point += 1

    #             if self.valve_index_point ==1:
    #                 self.logger.info("原点->阀门初始点")
    #             # 并行执行运动命令
    #                 left_task = self._async_move_arm_point(self.left_robot, APPROACH_POS_LEFT)
    #                 right_task = self._async_move_arm_point(self.right_robot, APPROACH_POS_RIGHT)
    #             elif self.valve_index_point ==2:
    #                 self.logger.info("最后一圈结束的阀门点->原点")
    #                 left_task = self._async_move_arm_point(self.left_robot, HOME_POS_LEFT)
    #                 right_task = self._async_move_arm_point(self.right_robot, HOME_POS_RIGHT)
    #             else:
    #                 logging.error(f"运动失败: {str(e)}")

    #             rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
                
    #             self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
    #             return all([rtnLeft == 0, rtnRight == 0])
            
    #         elif motion_type == "arc":
    #             self.logger.info("开始双臂协同---圆弧---运动...")

    #             self.valve_index_arc += 1

    #             if self.valve_index_arc ==1:
    #                 self.logger.info("第一圈阀门运动")
                
    #                 # 并行执行运动命令
    #                 left_task = self._async_move_arm_arc(self.left_robot, ARC_POS_LEFT2, ARC_JOINT_LEFT2, ARC_POS_LEFT3, ARC_JOINT_LEFT3)
    #                 right_task = self._async_move_arm_arc(self.right_robot, ARC_POS_RIGHT2, ARC_JOINT_RIGHT2, ARC_POS_RIGHT3, ARC_JOINT_RIGHT3)
    #             elif self.valve_index_arc ==2:
    #                 self.logger.info("第二圈阀门运动")
                    
    #                 # 并行执行运动命令
    #                 left_task = self._async_move_arm_arc(self.left_robot, ARC_POS_LEFT2, ARC_JOINT_LEFT2, ARC_POS_LEFT3, ARC_JOINT_LEFT3)
    #                 right_task = self._async_move_arm_arc(self.right_robot, ARC_POS_RIGHT2, ARC_JOINT_RIGHT2, ARC_POS_RIGHT3, ARC_JOINT_RIGHT3)
    #             else:
    #                 logging.error(f"运动失败: {str(e)}")
                
    #             rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
                
    #             self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
    #             return all([rtnLeft == 0, rtnRight == 0])

    #         elif motion_type == "linear":
    #             self.logger.info("开始双臂协同---直线---运动...")
                
    #             # 并行执行运动命令
    #             left_task = self._async_move_arm_linear(self.left_robot, APPROACH_POS_LEFT_SECOND, APPROACH_JOINT_LEFT_SECOND)
    #             right_task = self._async_move_arm_linear(self.right_robot, APPROACH_POS_RIGHT_SECOND, APPROACH_JOINT_RIGHT_SECOND)
                
    #             rtnLeft, rtnRight = await asyncio.gather(left_task, right_task)
                
    #             self.logger.info(f"左臂结果: {rtnLeft} | 右臂结果: {rtnRight}")
    #             return all([rtnLeft == 0, rtnRight == 0])
            
    #         TCPLeft = self.left_robot.GetActualTCPPose()
    #         TCPRight = self.right_robot.GetActualTCPPose()
            
    #         self.logger.info(f"TCPLeft: {TCPLeft}")
    #         self.logger.info(f"TCPRight: {TCPRight}")
    #         return True
            
    #     except Exception as e:
    #         logging.error(f"运动失败: {str(e)}")
    #         return False
        
    
    async def _wait_for_motion(self, robot):
        """等待单臂运动完成"""
        while True:
            await asyncio.sleep(0.1)
            _, motion_done = robot.GetRobotMotionDone()
            if motion_done:
                return True
    
    async def disconnect(self):
        """断开机械臂连接"""
        if self.left_robot:
            self.left_robot.CloseRPC()
            self.logger.info("左臂机器人连接已关闭")
        
        if self.right_robot:
            self.right_robot.CloseRPC()
            self.logger.info("右臂机器人连接已关闭")