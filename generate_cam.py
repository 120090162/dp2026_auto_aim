#实现参考https://jacobgil.github.io/pytorch-gradcam-book/Class%20Activation%20Maps%20for%20Object%20Detection%20With%20Faster%20RCNN.html
import argparse
import sys

def run(args):
    """
    在确认参数有效后，执行所有主要逻辑，包括导入和模型处理。
    """
    # 1. 只有在参数检查通过后才导入这些大型库
    import cv2
    import numpy as np
    import torch
    from PIL import Image
    import torchvision
    from pytorch_grad_cam import EigenCAM
    from pytorch_grad_cam.utils.model_targets import FasterRCNNBoxScoreTarget
    from pytorch_grad_cam.utils.image import show_cam_on_image, scale_cam_image
    from utils.general import non_max_suppression  # 从YOLOv5的utils导入NMS

    # --- 以下是将原始脚本中的所有辅助函数和类放在这里，以便它们可以访问上面导入的库 ---

    def draw_boxes(boxes, labels, classes, image, model_names):
        """
        在图像上绘制边界框和标签。
        """
        # 为每个类别随机生成一个颜色
        COLORS = np.random.uniform(0, 255, size=(len(model_names) + 1, 3))
        for i, box in enumerate(boxes):
            class_id = int(labels[i])
            class_name = str(classes[i])
            color = COLORS[class_id]
            cv2.rectangle(
                image,
                (int(box[0]), int(box[1])),
                (int(box[2]), int(box[3])),
                color, 2
            )
            cv2.putText(image, class_name, (int(box[0]), int(box[1] - 5)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2,
                        lineType=cv2.LINE_AA)
        return image

    def renormalize_cam_in_bounding_boxes(boxes, image_float_np, grayscale_cam):
        """
        在每个边界框内部将CAM归一化到[0, 1]范围，并在框外置零。
        """
        renormalized_cam = np.zeros(grayscale_cam.shape, dtype=np.float32)
        images = []
        for x1, y1, x2, y2 in boxes:
            # 创建一个临时图像，只在当前边界框内应用CAM
            img = np.zeros(grayscale_cam.shape, dtype=np.float32)
            # 对框内区域进行缩放
            box_cam = scale_cam_image(grayscale_cam[y1:y2, x1:x2].copy())
            img[y1:y2, x1:x2] = box_cam
            images.append(img)
        
        # 在重叠区域取最大值
        if images:
            renormalized_cam = np.max(np.float32(images), axis=0)
        
        renormalized_cam = scale_cam_image(renormalized_cam)
        cam_image = show_cam_on_image(image_float_np, renormalized_cam, use_rgb=True)
        return cam_image

    class FasterRCNNBoxScoreTarget(FasterRCNNBoxScoreTarget):
        pass

    class YOLOv5ModelWrapper(torch.nn.Module):
        """
        用于包装YOLOv5的核心模型(DetectionModel)。
        它的forward方法接收一个预处理过的tensor，并执行模型推理和NMS后处理。
        """
        def __init__(self, model):
            super(YOLOv5ModelWrapper, self).__init__()
            self.model = model

        def forward(self, x):
            output = self.model(x)
            
            if isinstance(output, (list, tuple)):
                preds = output[0]
            else:
                preds = output
            
            preds = non_max_suppression(preds, conf_thres=0.25, iou_thres=0.45, classes=None, agnostic=False)
            
            detections = preds[0]

            if detections is None or detections.shape[0] == 0:
                return [{"boxes": torch.empty((0, 4), device=x.device), 
                         "labels": torch.empty(0, dtype=torch.long, device=x.device), 
                         "scores": torch.empty(0, device=x.device)}]

            output = [{
                "boxes": detections[:, :4],
                "scores": detections[:, 4],
                "labels": detections[:, 5].long(),
            }]
            return output

    # --- 主要执行逻辑 ---
    
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"正在使用设备: {device}")

    # 1. 加载本地YOLOv5模型 (带AutoShape)
    yolov5_model = torch.hub.load('ultralytics/yolov5', 'custom', path=args.model).to(device)
    yolov5_model.eval()

    # 2. 加载原始图像
    image = np.array(Image.open(args.image).convert("RGB"))
    image_float_np = np.float32(image) / 255
    original_h, original_w, _ = image.shape

    # 3. 使用带AutoShape的模型运行一次预测，以获取原始尺寸下的边界框
    results = yolov5_model(image)
    preds = results.xyxy[0].cpu().numpy()
    
    if preds.shape[0] == 0:
        print("警告: 模型在该图像上未检测到任何目标。无法生成CAM。")
        cv2.imshow("No Detections", cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
        cv2.waitKey(0)
        cv2.destroyAllWindows()
        return

    boxes = preds[:, :4]
    labels = preds[:, 5].astype(int)
    class_names = [yolov5_model.names[i] for i in labels]

    # 4. 准备CAM
    # 4.1. 解包核心模型，去除AutoShape
    core_model = yolov5_model.model
    
    # 4.2. 将原始图像缩放到模型期望的尺寸
    resized_image = cv2.resize(image, (args.img_size, args.img_size))
    resized_image_float_np = np.float32(resized_image) / 255
    input_tensor = torchvision.transforms.ToTensor()(resized_image).unsqueeze(0).to(device)

    # 4.3. 将原始边界框坐标缩放到新的尺寸
    scale_w = args.img_size / original_w
    scale_h = args.img_size / original_h
    scaled_boxes = [[box[0] * scale_w, box[1] * scale_h, box[2] * scale_w, box[3] * scale_h] for box in boxes]

    # 4.4. 定义目标层和目标
    # 根据 robomasterv5s.yaml, Detect 层接收来自 17, 20, 23 层的输出
    # 我们将这三个 C3 层作为 CAM 的目标层
    target_layers = [core_model.model.model[17], core_model.model.model[20], core_model.model.model[23]] 
    targets = [FasterRCNNBoxScoreTarget(labels=labels, bounding_boxes=scaled_boxes)]
    
    # 4.5. 包装核心模型
    model = YOLOv5ModelWrapper(core_model)
    
    # 5. 初始化并运行EigenCAM
    cam = EigenCAM(model=model, target_layers=target_layers)
    grayscale_cam = cam(input_tensor=input_tensor, targets=targets)[0, :]
    
    # 6. 可视化
    grayscale_cam_resized = cv2.resize(grayscale_cam, (original_w, original_h))
    cam_image = show_cam_on_image(image_float_np, grayscale_cam_resized, use_rgb=True)
    image_with_bounding_boxes = draw_boxes(boxes, labels, class_names, cam_image, yolov5_model.names)
    final_image_bgr = cv2.cvtColor(image_with_bounding_boxes, cv2.COLOR_RGB2BGR)
    
    cv2.imshow('YOLOv5 CAM', final_image_bgr)
    cv2.waitKey(0)
    cv2.destroyAllWindows()


if __name__ == '__main__':
    # 首先，仅使用标准库来设置和解析参数
    parser = argparse.ArgumentParser(
        description='为YOLOv5生成类激活图 (CAM)',
        formatter_class=argparse.RawTextHelpFormatter # 格式化帮助信息，使其更易读
    )
    # 注意：这里移除了 `required=True`，以便进行手动检查
    parser.add_argument('--model', type=str, help='本地YOLOv5 .pt模型文件的路径')
    parser.add_argument('--image', type=str, help='本地输入图片的路径')
    parser.add_argument('--img-size', type=int, default=416, help='用于CAM推理的图像尺寸 (默认: 416)')
    
    args = parser.parse_args()

    # 在导入任何大型库之前，检查必需的参数是否存在
    if not args.model or not args.image:
        print("错误: 缺少必要的参数。请同时提供 --model 和 --image 路径。")
        print("\n使用示例:")
        print(f"  python {sys.argv[0]} --model /path/to/your/model.pt --image /path/to/your/image.jpg\n")
        parser.print_help()
        sys.exit(1) # 退出程序

    # 如果所有参数都已提供，则调用主函数来执行任务
    run(args)