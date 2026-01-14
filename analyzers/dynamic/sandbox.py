
import docker
import os
import tarfile
import io
import time
from typing import Dict, List, Any
from utils.logger import get_logger

class Sandbox:
    """Docker Sandbox for securely executing code."""

    def __init__(self, config=None):
        self.logger = get_logger()
        # Initialize Docker client
        try:
            self.client = docker.from_env()
            self.client.ping()
        except Exception as e:
            self.logger.warning(f"Failed to connect to Docker daemon: {e}")
            self.client = None

        # 预定义的包含必要工具的自定义镜像
        self.custom_images = {
            'python': 'argus-scanner-python:latest',
            'c': 'argus-scanner-gcc:latest',
            'cpp': 'argus-scanner-gcc:latest',
            'go': 'argus-scanner-golang:latest',
            'java': 'argus-scanner-openjdk:latest',
            'custom': 'argus-scanner-ubuntu:latest'
        }
        
        # 基础镜像映射（当自定义镜像不可用时回退）
        self.base_images = {
            'python': 'python:3.9',
            'c': 'gcc:latest',
            'cpp': 'gcc:latest',
            'go': 'golang:latest',
            'java': 'openjdk:11',
            'custom': 'ubuntu:20.04'
        }
        
        # 容器池管理
        self.container_pool = {}
        self.max_containers_per_image = 2
        
        # 超时设置
        self.default_timeout = 60  # 默认60秒超时
        
        # 预拉取常用镜像
        self._pre_pull_images()
        
    def is_available(self):
        return self.client is not None

    def _pre_pull_images(self):
        """预拉取常用镜像"""
        if not self.client:
            return
            
        # 只预拉取基础镜像，避免占用过多空间
        for image in set(self.base_images.values()):
            try:
                # 检查镜像是否已存在
                self.client.images.get(image)
                self.logger.debug(f"Image {image} already exists")
            except docker.errors.ImageNotFound:
                try:
                    self.logger.info(f"Pre-pulling image: {image}")
                    # 异步拉取，不阻塞初始化
                    import threading
                    def pull_image(img):
                        try:
                            self.client.images.pull(img)
                            self.logger.info(f"Successfully pulled image: {img}")
                        except Exception as e:
                            self.logger.warning(f"Failed to pull image {img}: {e}")
                    
                    thread = threading.Thread(target=pull_image, args=(image,))
                    thread.daemon = True
                    thread.start()
                except Exception as e:
                    self.logger.warning(f"Failed to start pull for image {image}: {e}")

    def _get_or_create_container(self, image):
        """获取或创建一个容器"""
        if not self.client:
            return None
            
        # 检查容器池中是否有可用容器
        if image not in self.container_pool:
            self.container_pool[image] = []
            
        # 查找可用容器
        for container in self.container_pool[image]:
            try:
                # 检查容器是否还在运行
                container.reload()
                if container.status == 'running':
                    return container
            except:
                # 容器不存在，从池中移除
                self.container_pool[image].remove(container)
        
        # 如果没有可用容器且未达到最大数量，则创建新容器
        if len(self.container_pool[image]) < self.max_containers_per_image:
            try:
                container = self.client.containers.run(
                    image,
                    command="/bin/sleep 3600", # 保持容器运行
                    detach=True,
                    tty=True,
                    stdin_open=True,
                    cap_add=['SYS_PTRACE'],
                    security_opt=['seccomp:unconfined']
                )
                self.container_pool[image].append(container)
                return container
            except Exception as e:
                self.logger.error(f"Failed to create container for image {image}: {e}")
        
        return None

    def _install_strace(self, container):
        """安装strace到容器中"""
        try:
            # 检查strace是否已安装
            exit_code, _ = container.exec_run("which strace")
            if exit_code == 0:
                return True
                
            # 安装strace
            self.logger.info("Installing strace in container...")
            
            # 检查包管理器类型
            exit_code, _ = container.exec_run("which apt-get")
            if exit_code == 0:
                # 使用apt-get安装
                container.exec_run("apt-get update -y", detach=True)
                container.exec_run("apt-get install -y strace", detach=True)
            else:
                # 尝试使用apk
                exit_code, _ = container.exec_run("which apk")
                if exit_code == 0:
                    container.exec_run("apk add --no-cache strace", detach=True)
                else:
                    self.logger.warning("No supported package manager found in container")
                    return False
                    
            return True
        except Exception as e:
            self.logger.error(f"Failed to install strace: {e}")
            return False

    def run(self, executable: Dict, files: List[str]) -> Dict[str, Any]:
        """执行可执行文件及其相关文件。"""
        if not self.client:
            return {'error': 'Docker daemon not available'}
            
        language = executable.get('type', 'python')
        cmd = executable.get('cmd')
        target_path = executable.get('path')
        
        # 确定挂载目录
        if os.path.isdir(target_path):
            mount_dir = os.path.abspath(target_path)
        else:
            mount_dir = os.path.abspath(os.path.dirname(target_path))
            
        # 选择镜像（优先使用自定义镜像）
        target_image = self.custom_images.get(language)
        
        # 检查自定义镜像是否可用，不可用则使用基础镜像
        try:
            self.client.images.get(target_image)
        except docker.errors.ImageNotFound:
            self.logger.debug(f"Custom image {target_image} not found, using base image")
            target_image = self.base_images.get(language, 'python:3.9')
            
        # 获取或创建容器
        container = self._get_or_create_container(target_image)
        if not container:
            # 如果容器池已满或创建失败，创建一次性容器
            self.logger.warning(f"Container pool full for {target_image}, creating temporary container")
            try:
                container = self.client.containers.run(
                    target_image,
                    command="/bin/sleep 3600",
                    detach=True,
                    volumes={mount_dir: {'bind': '/app', 'mode': 'rw'}},
                    working_dir='/app',
                    cap_add=['SYS_PTRACE'],
                    security_opt=['seccomp:unconfined']
                )
                is_temporary = True
            except Exception as e:
                self.logger.error(f"Failed to create container: {e}")
                return {'error': str(e)}
        else:
            is_temporary = False

        try:
            # 安装strace（如果需要）
            self._install_strace(container)

            # 运行命令并收集系统调用
            final_cmd = f"timeout {self.default_timeout} strace -f -o /tmp/strace.log {cmd}"
            self.logger.info(f"Executing in container: {final_cmd}")
            
            # 执行命令
            exec_res = container.exec_run(
                ["/bin/sh", "-c", final_cmd],
                workdir='/app'
            )
            
            # 读取strace日志
            strace_out = ""
            try:
                # 使用更高效的方式读取日志
                exec_res_log = container.exec_run(["/bin/cat", "/tmp/strace.log"])
                strace_out = exec_res_log.output.decode('utf-8', errors='ignore')
            except Exception as e:
                self.logger.warning(f"Could not retrieve strace log: {e}")

            # 清理临时文件
            try:
                container.exec_run(["/bin/rm", "/tmp/strace.log"])
            except Exception:
                pass

            return {
                'exit_code': exec_res.exit_code,
                'stdout': exec_res.output.decode('utf-8', errors='ignore'),
                'strace_log': strace_out
            }

        except Exception as e:
            self.logger.error(f"Sandbox Error: {e}")
            return {'error': str(e)}
        finally:
            if container and is_temporary:
                # 只清理临时容器，容器池中的容器保持运行
                try:
                    container.kill()
                    container.remove()
                except:
                    pass

    def cleanup(self):
        """清理所有容器资源"""
        if not self.client:
            return
            
        self.logger.info("Cleaning up sandbox containers...")
        
        # 清理容器池中的所有容器
        for image, containers in self.container_pool.items():
            for container in containers:
                try:
                    container.kill()
                    container.remove()
                except Exception as e:
                    self.logger.warning(f"Failed to clean up container: {e}")
            self.container_pool[image] = []
        
        # 清理可能存在的临时容器
        try:
            # 查找所有由当前进程创建的容器
            containers = self.client.containers.list(filters={'ancestor': list(set(self.base_images.values()))})
            for container in containers:
                try:
                    container.kill()
                    container.remove()
                except Exception as e:
                    self.logger.warning(f"Failed to clean up temporary container: {e}")
        except Exception as e:
            self.logger.warning(f"Failed to list containers for cleanup: {e}")
            
    def run_with_strace(self, file_path, language, timeout=30):
        """Run a file in a docker container with strace monitoring.
        Returns: (exit_code, stdout, stderr, strace_output)
        """
        # Prepare mount or file copy
        abs_path = os.path.abspath(file_path)
        file_name = os.path.basename(abs_path)

        # Determine execution command
        run_cmd_str = ""
        if language == 'python':
            run_cmd_str = f"python {file_name}"
        elif language == 'c':
            run_cmd_str = f"gcc {file_name} -o app && ./app"
        elif language == 'cpp':
            run_cmd_str = f"g++ {file_name} -o app && ./app"
        elif language == 'go':
            run_cmd_str = f"go run {file_name}"
        elif language == 'java':
            # Assuming filename matches class name for simplicity
            class_name = os.path.splitext(file_name)[0]
            run_cmd_str = f"javac {file_name} && java {class_name}"
        else:
            run_cmd_str = file_name # Default to just running the file

        executable = {
            'type': language,
            'path': file_path,
            'cmd': run_cmd_str
        }
        res = self.run(executable, [])
        
        # Map the new run method's dictionary output to the old tuple format
        exit_code = res.get('exit_code', -1)
        stdout = res.get('stdout', '')
        stderr = res.get('error', '') # Map 'error' from new method to stderr
        strace_output = res.get('strace_log', '')

        return exit_code, stdout, stderr, strace_output
