import cv2
import numpy as np
import os
import random
import shutil
import argparse
from tqdm import tqdm

def yolo_to_pixel(yolo_box, img_width, img_height):
    """
    将YOLO格式的归一化边界框坐标转换为像素坐标 (xmin, ymin, xmax, ymax)。
    """
    x_center, y_center, w, h = yolo_box
    x_center *= img_width
    y_center *= img_height
    w *= img_width
    h *= img_height
    xmin = int(x_center - w / 2)
    ymin = int(y_center - h / 2)
    xmax = int(x_center + w / 2)
    ymax = int(y_center + h / 2)
    return xmin, ymin, xmax, ymax

def calculate_ioa(box_coco, box_label):
    """
    计算插入的coco图片框(box_coco)与原标签框(box_label)的IoA (Intersection over Area)。
    IoA = Intersection Area / Area of box_coco
    两个box的格式都应为 (xmin, ymin, xmax, ymax)。
    """
    coco_xmin, coco_ymin, coco_xmax, coco_ymax = box_coco
    label_xmin, label_ymin, label_xmax, label_ymax = box_label

    # 计算交集矩形的坐标
    inter_xmin = max(coco_xmin, label_xmin)
    inter_ymin = max(coco_ymin, label_ymin)
    inter_xmax = min(coco_xmax, label_xmax)
    inter_ymax = min(coco_ymax, label_ymax)

    # 计算交集面积
    inter_area = max(0, inter_xmax - inter_xmin) * max(0, inter_ymax - inter_ymin)
    
    # 计算box_coco的面积
    coco_area = (coco_xmax - coco_xmin) * (coco_ymax - coco_ymin)
    
    if coco_area == 0:
        return 0 # 避免除以零

    return inter_area / coco_area

def main(args):
    """主函数，执行数据增强流程。"""
    
    # 路径校验
    train_img_path = os.path.join(args.train_folder, 'images')
    train_label_path = os.path.join(args.train_folder, 'labels')
    coco_img_path = 'datasets/cocoimg'

    if not os.path.isdir(train_img_path) or not os.path.isdir(train_label_path):
        print(f"错误：在 '{args.train_folder}' 中未找到 'images' 和 'labels' 文件夹。")
        return
    if not os.path.isdir(coco_img_path):
        print(f"错误：未找到 '{coco_img_path}' 文件夹。")
        return

    # 获取文件列表
    train_images = [f for f in os.listdir(train_img_path) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
    coco_image_files = [f for f in os.listdir(coco_img_path) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]

    if not coco_image_files:
        print("错误：cocoimg文件夹为空，无法进行增强。")
        return
        
    # ==================================================================
    # 优化点：预加载所有COCO图片到内存，避免在循环中重复读取磁盘
    # 注意：如果cocoimg数据集非常大，这可能会消耗大量内存。
    # ==================================================================
    print("正在预加载COCO图片到内存...")
    loaded_coco_images = []
    for coco_file in tqdm(coco_image_files, desc="加载COCO图片"):
        img = cv2.imread(os.path.join(coco_img_path, coco_file))
        if img is not None:
            loaded_coco_images.append(img)
            
    if not loaded_coco_images:
        print("错误：无法加载任何COCO图片。")
        return
    print(f"成功加载 {len(loaded_coco_images)} 张COCO图片。")


    force_augment_next = False # 强制增强下一张图片的标志
    
    # 使用tqdm创建进度条
    pbar = tqdm(train_images, desc="增强进度")
    for img_name in pbar:
        # 如果原始图片已经是增强过的图片，则跳过
        if '_coco.' in img_name:
            continue
            
        augment_this_image = False
        if force_augment_next:
            augment_this_image = True
            force_augment_next = False # 重置标志
            pbar.set_postfix_str("强制增强中...")
        elif random.random() < args.probability:
            augment_this_image = True
            pbar.set_postfix_str("概率触发增强...")

        if augment_this_image:
            base_img_path = os.path.join(train_img_path, img_name)
            base_label_name = os.path.splitext(img_name)[0] + '.txt'
            base_label_path = os.path.join(train_label_path, base_label_name)

            if not os.path.exists(base_label_path):
                continue
            
            # 读取主图和标签
            base_img = cv2.imread(base_img_path)
            if base_img is None:
                print(f"警告: 无法读取图片 {img_name}，跳过。")
                continue
                
            h_base, w_base, _ = base_img.shape
            
            original_labels = []
            with open(base_label_path, 'r') as f:
                for line in f:
                    parts = line.strip().split()
                    yolo_box = [float(p) for p in parts[1:]]
                    pixel_box = yolo_to_pixel(yolo_box, w_base, h_base)
                    original_labels.append(pixel_box)

            successful_insertions = 0
            augmented_img = base_img.copy()
            
            # 尝试插入指定张数的coco图片
            for i in range(args.num_insertions):
                is_inserted = False
                # 为每次插入尝试100次，避免因无法找到合适位置而死循环
                for _ in range(100):
                    # ==========================================================
                    # 优化点：直接从内存中随机选择一张预加载的COCO图片
                    # 使用 .copy() 确保后续的resize操作不会修改内存中的原始图片
                    # ==========================================================
                    coco_img = random.choice(loaded_coco_images).copy()

                    # 缩放coco图片
                    target_area = (h_base * w_base) / 16
                    h_coco, w_coco, _ = coco_img.shape
                    scale_ratio = np.sqrt(target_area / (h_coco * w_coco))
                    new_w, new_h = int(w_coco * scale_ratio), int(h_coco * scale_ratio)
                    
                    if new_w == 0 or new_h == 0: continue
                    
                    coco_resized = cv2.resize(coco_img, (new_w, new_h))

                    # 随机选择插入位置
                    max_x = w_base - new_w
                    max_y = h_base - new_h
                    if max_x <= 0 or max_y <= 0: continue
                    
                    x_offset = random.randint(0, max_x)
                    y_offset = random.randint(0, max_y)
                    
                    # 定义插入框的像素坐标
                    coco_box_pixel = (x_offset, y_offset, x_offset + new_w, y_offset + new_h)
                    
                    # IoA检测
                    collision = False
                    for label_box in original_labels:
                        if calculate_ioa(coco_box_pixel, label_box) >= 0.3:
                            collision = True
                            break
                    
                    # 如果没有碰撞，则插入图片
                    if not collision:
                        roi = augmented_img[y_offset:y_offset+new_h, x_offset:x_offset+new_w]
                        alpha = random.uniform(args.alpha_min, args.alpha_max)
                        beta = 1.0 - alpha
                        # 使用cv2.addWeighted进行混合
                        augmented_img[y_offset:y_offset+new_h, x_offset:x_offset+new_w] = cv2.addWeighted(roi, beta, coco_resized, alpha, 0)
                        
                        successful_insertions += 1
                        is_inserted = True
                        break # 单张插入成功，跳出尝试循环
                
                if not is_inserted:
                    pbar.set_postfix_str(f"警告: {img_name} 的第{i+1}张插入失败")

            # 如果至少成功插入一张，则保存新文件和标签
            if successful_insertions > 0:
                base_name_without_ext, ext = os.path.splitext(img_name)
                new_img_name = f"{base_name_without_ext}_coco{ext}"
                new_label_name = f"{base_name_without_ext}_coco.txt"

                cv2.imwrite(os.path.join(train_img_path, new_img_name), augmented_img)
                shutil.copy2(base_label_path, os.path.join(train_label_path, new_label_name))
            else:
                # 增强失败，设置标志，强制增强下一张
                force_augment_next = True
                pbar.set_postfix_str(f"增强失败: {img_name}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="YOLOv5数据集随机加入COCO图片进行数据增强 (优化版)")
    parser.add_argument("--train_folder", type=str, default="datasets/train",
                        help="指向训练文件夹的路径，应包含images和labels子文件夹。")
    parser.add_argument("--probability", type=float, default=0.5,
                        help="对每张图片应用增强的概率。")
    parser.add_argument("--num_insertions", type=int, default=3,
                        help="每张增强图片中尝试插入的COCO图片的最大数量。")
    parser.add_argument("--alpha_min", type=float, default=0.4,
                        help="混合透明度的最小值。")
    parser.add_argument("--alpha_max", type=float, default=0.8,
                        help="混合透明度的最大值。")

    args = parser.parse_args()
    main(args)
    print("\n脚本执行完毕。")