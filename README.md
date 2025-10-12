# 配环境
## Install uv
```bash
#MacOS&Linux:
curl -LsSf https://astral.sh/uv/install.sh | sh
#Windows:
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
## Install CUDA
https://developer.nvidia.com/cuda-toolkit-archive
```python
#测试cuda安装
import torch
print(torch.cuda.is_available()) #返回true表示安装成功
print(torch.cuda.device_count())
print(torch.cuda.get_device_name(0))
```

## Install git and python
winget install --id Git.Git -e --source winget
winget install --id Python.Python.3.12 --source winget  --scope machine
git clone https://github.com/Chr0mium24/robomaster-cv.git

## Python initialize
```powershell
uv venv
#macOS
source .venv/bin/activate
#windows
Set-ExecutionPolicy -ExecutionPolicy ByPass

.venv\Scripts\activate.ps1
#根据网页提示输入命令安装torch https://pytorch.org/get-started/locally/
#类似这样 uv pip install torch==1.13.0+cu117 torchvision==0.14.0+cu117 torchaudio==0.13.0 --index-url https://download.pytorch.org/whl/cu117
#然后安装依赖
uv pip install -r requirements.txt
```

## Download weights
```bash
wget https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5s.pt
wget https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5n.pt
```
# 运行代码
## Data strengthen
put datasets at working directory, and put cocoimg in datasets/cocoimg/
then run:
```bash
python3 split_datasets.py #分割
python3 random_coco.py
```

大模型小数据和小模型大数据的结果差不多其实。但是小数据效果比较好(416)
```bash
python3 train.py --img 416 --data data/robomaster.yaml --weights yolov5s.pt --cfg models/robomasterv5s.yaml --hyp data/hyps/hyp.robomaster.SGD.yaml --batch-size 8 --epochs 50

python3 train.py --img 640 --data data/robomaster.yaml --weights yolov5n.pt --cfg models/robomasterv5n.yaml --hyp data/hyps/hyp.robomaster.SGD.yaml --batch-size 8 --epochs 50

python3 train.py --img 640 --data data/robomaster.yaml --weights yolov5m.pt --cfg models/robomasterv5m.yaml --hyp data/hyps/hyp.robomaster.SGD.yaml --batch-size 8 --epochs 50
```


## Detect
绘制模型的CAM图用于分析模型训练情况
```bash
python generate_cam.py --model /weights/v5m416.pt --data data/robomaster.yaml --image test.jpg
```

检测视频
```bash
python detect.py --weights /weights/v5m416.pt --source test.mp4 --conf 0.5 #conf使用F1里面最大confidence对应的值
```
执行检测后，YOLOv5 会自动将结果保存在 runs/detect/ 目录下


# 标注工作流
```bash
ffmpeg -i <输入视频文件> -r <提取频率(一秒几张)> <输出图片格式(%04d意为4位数字0填充，如0001.png填充)>
ffmpeg -i input.mp4 -r 3 image_%04d.png
```
标注网页：http://makesense.bimant.com/

标注预览器：app/yolo_viewer.html

标注编辑器：app/label_editor.html