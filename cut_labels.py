import os
from tqdm import tqdm

def convert_polygon_to_bbox_truncated(label_folder):
    """
    遍历指定文件夹下的所有txt标签文件，
    将多边形格式（使用前 4 个坐标 x1, y1, x2, y2）转换为边界框格式，并直接覆盖原文件。
    
    警告：这种方法会导致不准确的边界框，因为它忽略了多边形的其他点，
          并且假设前两个点是边界框的对角点。
    """
    print(f"开始转换 '{label_folder}' 中的标签文件 (截断模式)...")
    
    label_files = [f for f in os.listdir(label_folder) if f.endswith('.txt')]
    
    for filename in tqdm(label_files, desc="转换进度"):
        filepath = os.path.join(label_folder, filename)
        new_lines = []
        
        with open(filepath, 'r') as f:
            lines = f.readlines()
        
        for line in lines:
            parts = line.strip().split()
            if not parts: continue
            
            class_id = parts[0]
            coords = [float(p) for p in parts[1:]]
            
            # 如果是多边形格式 (坐标数 > 4)
            if len(coords) > 4 and len(coords) % 2 == 0:
                # *** 核心修改部分：只取前 4 个坐标 ***
                x1, y1, x2, y2 = coords[:4]
                
                # 计算边界框的 min/max 坐标
                # 确保 x1 是最小的 x，x2 是最大的 x (以防顺序颠倒)
                min_x = min(x1, x2)
                max_x = max(x1, x2)
                min_y = min(y1, y2)
                max_y = max(y1, y2)
                
                # 计算 YOLO 格式的中心点和宽高 (假设它们都是归一化坐标)
                w = max_x - min_x
                h = max_y - min_y
                x_center = min_x + w / 2
                y_center = min_y + h / 2
                
                # 创建新的边界框行
                new_line = f"{class_id} {x_center:.6f} {y_center:.6f} {w:.6f} {h:.6f}\n"
                new_lines.append(new_line)
            else:
                # 如果已经是边界框或格式不符，则保留原样
                new_lines.append(line)
        
        # 将转换后的内容写回原文件
        with open(filepath, 'w') as f:
            f.writelines(new_lines)
            
    print("所有标签文件已成功统一为边界框格式 (截断前 4 坐标)！")

if __name__ == "__main__":
    # 对你的 labels 文件夹执行转换
    convert_polygon_to_bbox_truncated('datasets/labels')