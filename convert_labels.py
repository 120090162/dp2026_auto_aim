import os
from tqdm import tqdm

def convert_polygon_to_bbox(label_folder):
    """
    遍历指定文件夹下的所有txt标签文件，
    将多边形格式转换为边界框格式，并直接覆盖原文件。
    """
    print(f"开始转换 '{label_folder}' 中的标签文件...")
    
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
                x_coords = coords[0::2]
                y_coords = coords[1::2]
                
                min_x, max_x = min(x_coords), max(x_coords)
                min_y, max_y = min(y_coords), max(y_coords)
                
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
            
    print("所有标签文件已成功统一为边界框格式！")

if __name__ == "__main__":
    # 对你的 train 和 val 文件夹下的 labels 都执行转换
    convert_polygon_to_bbox('datasets/labels')
